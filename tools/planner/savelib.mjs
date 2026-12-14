// Save analysis shared by save-info.mjs (report) and the 3D viewer (tools/viewer/extract.mjs).
// The save is untrusted data: it is only parsed. Positions are game world metres (x east, y south, z up).
//   parseSave(file)          -> ctx { file, save, header, objs, byName, children }
//   loadGameData()           -> sf-game-data.json (SF_GAME_DATA overrides the path)
//   tagBuildings(ctx)        -> Map instanceName -> building id ("CPG9"), kept in a registry so it stays the same in later saves
//   analyze(ctx, gd, {tags}) -> { header, unlocks, where, power, machines, balance, inventory, factories, fluidNetworks }
// Rates: "max" is what the machines would do at their clock speed with full input; "now" scales that by the machine's own
// productivity measurement (share of the last ~5 minutes it was producing), so it is the current real rate.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { Parser } from '../bp-lab/node_modules/@etothepii/satisfactory-file-parser/build/index.js';

export const HERE = path.dirname(fileURLToPath(import.meta.url));
export const ROOT = path.resolve(HERE, '../..');
export const GD_PATH = process.env.SF_GAME_DATA || path.join(ROOT, 'references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json');
export { Parser };

export const cls = (o) => (o?.typePath || '').split('.').pop();
export const leaf = (p) => (p || '').split('.').pop();
export const val = (o, k, d) => { const p = o?.properties?.[k]; return p === undefined ? d : (p.value ?? p.values ?? d); };
export const owner = (instanceName) => instanceName.slice(0, instanceName.lastIndexOf('.'));
export const posM = (o) => { const t = o?.transform?.translation || {}; return [+(t.x || 0) / 100, +(t.y || 0) / 100, +(t.z || 0) / 100].map((v) => Math.round(v * 10) / 10); };
// A dismantled lightweight can retain its transform until the instance table
// is compacted. Keep older save formats which do not expose all four fields.
export const placedInstance = (i) => !(i.usedRecipe?.pathName === '' &&
  i.usedSwatchSlot?.pathName === '' && i.blueprintProxy?.pathName === '' && i.builtBy?.playerInfoTableIndex === -1);

// save time: the parser gives Unix milliseconds as a string (the file itself stores .NET ticks, 100 ns since 0001-01-01)
export const saveTime = (t) => {
  try {
    const n = BigInt(t), ms = n > 10n ** 15n ? (n - 621355968000000000n) / 10000n : n;
    return new Date(Number(ms)).toISOString().slice(0, 16).replace('T', ' ') + ' UTC';
  } catch { return String(t); }
};
export const hms = (s) => `${Math.floor(s / 3600)}h ${String(Math.floor(s / 60) % 60).padStart(2, '0')}m`;

export function loadGameData(p = GD_PATH) { return JSON.parse(fs.readFileSync(p, 'utf8')); }

// --- building ids: type and number, e.g. "CPG9" (the 9th coal-powered generator) ---
// Numbered the first time a building is seen, in reading order (north to south in 25 m rows, then west to east). The
// registry keeps every id by the building's instance name (the game's own id for it), so a building keeps its number in
// later saves, new buildings get the next free number, and a dismantled building's number is never reused.
// Registry: <repo>/tools/planner/runs/tags/<session>.json (gitignored; SF_TAGS_DIR overrides the folder). Without it the
// numbers are worked out again from the save, which gives the same ids for the same save but not for a later one.
export const TAG_PREFIX = {
  Build_SmelterMk1_C: 'SML', Build_FoundryMk1_C: 'FDY', Build_ConstructorMk1_C: 'CON', Build_AssemblerMk1_C: 'ASM', Build_ManufacturerMk1_C: 'MFR',
  Build_OilRefinery_C: 'REF', Build_Packager_C: 'PKG', Build_Blender_C: 'BLD', Build_HadronCollider_C: 'PAC', Build_Converter_C: 'CNV', Build_QuantumEncoder_C: 'QEN',
  Build_MinerMk1_C: 'MIN', Build_MinerMk2_C: 'MIN', Build_MinerMk3_C: 'MIN', Build_WaterPump_C: 'WEX', Build_OilPump_C: 'OIL',
  Build_FrackingSmasher_C: 'RWP', Build_FrackingExtractor_C: 'RWE',
  Build_GeneratorCoal_C: 'CPG', Build_GeneratorFuel_C: 'FPG', Build_GeneratorBiomass_C: 'BPG', Build_GeneratorBiomass_Automated_C: 'BPG',
  Build_GeneratorNuclear_C: 'NPP', Build_GeneratorGeoThermal_C: 'GEO', Build_PowerStorageMk1_C: 'BAT', Build_PowerSwitch_C: 'PSW', Build_PriorityPowerSwitch_C: 'PSW',
  Build_StorageContainerMk1_C: 'STO', Build_StorageContainerMk2_C: 'IST', Build_StoragePlayer_C: 'BOX', Build_PipeStorageTank_C: 'TNK', Build_IndustrialTank_C: 'ITK',
  Build_CentralStorage_C: 'DDU', Build_TrainStation_C: 'TRS', Build_TrainDockingStation_C: 'FRT', Build_TrainDockingStationLiquid_C: 'FFP', Build_TruckStation_C: 'TKS',
  Build_DroneStation_C: 'DRN', Build_PipeHyperStart_C: 'HYP',
  Build_ConveyorAttachmentSplitter_C: 'SPL', Build_ConveyorAttachmentSplitterSmart_C: 'SSP', Build_ConveyorAttachmentSplitterProgrammable_C: 'PSP',
  Build_ConveyorAttachmentMerger_C: 'MRG', Build_ConveyorAttachmentMergerPriority_C: 'PMG', Build_PipelinePump_C: 'PMP', Build_PipelinePumpMk2_C: 'PMP',
  Build_Valve_C: 'VLV', Build_PipelineJunction_Cross_C: 'PJN', Build_ResourceSink_C: 'SNK', Build_ResourceSinkShop_C: 'SHP', Build_SpaceElevator_C: 'ELV',
  Build_TradingPost_C: 'HUB', Build_Mam_C: 'MAM', Build_Workshop_C: 'WSH',
  BP_Locomotive_C: 'LOC', BP_FreightWagon_C: 'WAG', BP_Truck_C: 'TRK', BP_Tractor_C: 'TRC', BP_Explorer_C: 'EXP',
};
export function tagFile(ctx) {
  const dir = process.env.SF_TAGS_DIR || path.join(ROOT, 'tools/planner/runs/tags');
  return path.join(dir, `${String(ctx.header.sessionName || 'session').replace(/[^\w.-]+/g, '_')}.json`);
}
export function tagBuildings(ctx, { file = tagFile(ctx), write = true } = {}) {
  let reg = { session: ctx.header.sessionName, tags: {}, next: {} };
  try { reg = { ...reg, ...JSON.parse(fs.readFileSync(file, 'utf8')) }; } catch { /* first save of this session */ }
  const row = (o) => Math.floor((+o.transform?.translation?.y || 0) / 2500), x = (o) => +o.transform?.translation?.x || 0;
  const fresh = ctx.objs.filter((o) => TAG_PREFIX[cls(o)] && !reg.tags[o.instanceName])
    .sort((a, b) => row(a) - row(b) || x(a) - x(b) || a.instanceName.localeCompare(b.instanceName));
  for (const o of fresh) { const p = TAG_PREFIX[cls(o)]; reg.next[p] = (reg.next[p] || 0) + 1; reg.tags[o.instanceName] = `${p}${reg.next[p]}`; }
  if (write && fresh.length) {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, JSON.stringify({ ...reg, updated: saveTime(ctx.header.saveDateTime), count: Object.keys(reg.tags).length }, null, 1));
  }
  const out = new Map();
  for (const o of ctx.objs) if (reg.tags[o.instanceName]) out.set(o.instanceName, reg.tags[o.instanceName]);
  return out;
}

export function parseSave(file) {
  const buf = fs.readFileSync(file);
  const save = Parser.ParseSave(path.basename(file, '.sav'), buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength), { throwErrors: false });
  const objs = Object.values(save.levels).flatMap((l) => l.objects || []);
  const byName = new Map(objs.map((o) => [o.instanceName, o]));
  const children = new Map();   // actor instanceName -> its components
  for (const o of objs) {
    const n = o.instanceName || '';
    const i = n.lastIndexOf('.');
    if (i > 0 && byName.has(n.slice(0, i))) { const k = n.slice(0, i); if (!children.has(k)) children.set(k, []); children.get(k).push(o); }
  }
  return { file, save, header: save.header, objs, byName, children };
}

const PURITY = { impure: 0.5, normal: 1, pure: 2 };
const PRODUCTION = /^Build_(SmelterMk1|ConstructorMk1|AssemblerMk1|FoundryMk1|ManufacturerMk1|OilRefinery|Packager|Blender|HadronCollider|Converter|QuantumEncoder)_C$/;
const STORAGE = /^Build_(StorageContainerMk[12]|StoragePlayer|StorageIntegrated|CentralStorage|TrainDockingStation(Liquid)?|TruckStation|DroneStation|PipeStorageTank|IndustrialTank)_C$/;
const CONNECT = /^(FGFactoryConnectionComponent|FGPipeConnectionComponent|FGPipeConnectionFactory|FGPipeConnectionComponentHyper)$/;

function util(o) {   // share of the last productivity window spent producing
  const ld = val(o, 'mLastProductivityMeasurementDuration', 0), lp = val(o, 'mLastProductivityMeasurementProduceDuration', 0);
  if (ld > 0) return Math.min(1, lp / ld);
  const cd = val(o, 'mCurrentProductivityMeasurementDuration', 0), cp = val(o, 'mCurrentProductivityMeasurementProduceDuration', 0);
  return cd > 0 ? Math.min(1, cp / cd) : 0;
}

function stacks(inv, I, iname) {   // FGInventoryComponent -> { item display name: amount } (fluids in m3)
  const out = {};
  for (const v of val(inv, 'mInventoryStacks', []) || []) {
    const c = leaf(v.properties?.Item?.value?.itemReference?.pathName), n = v.properties?.NumItems?.value || 0;
    if (!c || !n) continue;
    const it = I[c], fluid = it && it.form && it.form !== 'solid';
    const name = iname(c);
    out[name] = (out[name] || 0) + (fluid ? n / 1000 : n);
  }
  return out;
}

export function analyze(ctx, gd, { tags = new Map() } = {}) {
  const { objs, byName, children, header: h } = ctx;
  const G = gd.gameData, B = G.buildings, R = G.recipes, S = G.schematics, I = { ...G.resources, ...G.items };   // raw resources (ores, water, oil) live in resources
  const nodeById = Object.fromEntries(gd.resourceNodes.map((n) => [n.id, n]));
  const RAW = { Desc_OreGold_C: 'Caterium Ore', Desc_Stone_C: 'Limestone', Desc_OreIron_C: 'Iron Ore', Desc_OreCopper_C: 'Copper Ore', Desc_RawQuartz_C: 'Raw Quartz',
    Desc_OreBauxite_C: 'Bauxite', Desc_OreUranium_C: 'Uranium', Desc_Sulfur_C: 'Sulfur', Desc_Coal_C: 'Coal', Desc_SAM_C: 'SAM', Desc_LiquidOil_C: 'Crude Oil',
    Desc_Water_C: 'Water', Desc_NitrogenGas_C: 'Nitrogen Gas', Desc_ResourceSinkCoupon_C: 'FICSIT Coupon' };
  const iname = (c) => I[c]?.displayName || G.resources?.[c]?.displayName || RAW[c] || c.replace(/^Desc_|_C$/g, '');
  const unit = (c) => (I[c]?.form && I[c].form !== 'solid' ? 'm3' : 'items');

  // --- unlocks ---
  const sm = objs.find((o) => cls(o) === 'BP_SchematicManager_C');
  const bought = (val(sm, 'mPurchasedSchematics', []) || []).map((v) => leaf(v.pathName));
  const known = bought.map((c) => S[c]).filter(Boolean);
  const milestones = known.filter((s) => s.type === 'milestone');
  const tier = Math.max(0, ...milestones.map((s) => s.tier));
  const milestonesByTier = {};
  for (const s of milestones) (milestonesByTier[s.tier] ||= []).push(s.displayName);
  const has = (n) => milestones.some((s) => s.displayName === n);
  const designer = has('FICSIT Blueprints Mk.3') ? 'Mk3 (48 m)' : has('FICSIT Blueprints Mk.2') ? 'Mk2 (40 m)' : has('FICSIT Blueprints') ? 'Mk1 (32 m)' : 'none';
  const gpm = objs.find((o) => cls(o) === 'BP_GamePhaseManager_C');
  const phase = (k) => (leaf(val(gpm, k, {})?.pathName) || '').replace('GP_Project_Assembly_Phase_', 'phase ');
  const rm = objs.find((o) => cls(o) === 'BP_ResearchManager_C');
  const notBought = {};
  for (const s of Object.values(S)) if (s.type === 'milestone' && s.tier <= Math.max(tier + 1, 1) && !milestones.some((m) => m.className === s.className)) (notBought[s.tier] ||= []).push(s.displayName);
  const hardDrives = known.filter((s) => s.type === 'hard_drive' || s.type === 'alternate');
  const unlocks = {
    tier, designer, milestonesByTier, notBought, spaceElevator: { current: phase('mCurrentGamePhase'), target: phase('mTargetGamePhase') },
    researchTrees: (val(rm, 'mUnlockedResearchTrees', []) || []).map((v) => leaf(v.pathName).replace(/^BPD_ResearchTree_|_C$/g, '')),
    mam: known.filter((s) => s.type === 'mam').map((s) => s.displayName).sort(),
    alternates: hardDrives.map((s) => s.displayName).sort(),
    unknownSchematics: bought.filter((c) => !S[c]),
    // the unlock basis for the planners (techlevel.unlocked(..., bought=...)): every purchased schematic class, the MAM
    // research classes and the recipe classes of the hard-drive alternates bought
    schematics: [...new Set(bought)].sort(),
    mamClasses: known.filter((s) => s.type === 'mam').map((s) => s.className).sort(),
    alternateRecipes: [...new Set(hardDrives.flatMap((s) => s.unlocksRecipes || []))].sort(),
  };

  // --- where ---
  const hub = objs.find((o) => cls(o) === 'Build_TradingPost_C');
  const ps = objs.find((o) => cls(o) === 'BP_PlayerState_C');
  const me = objs.find((o) => cls(o) === 'Char_Player_C');
  const built = objs.filter((o) => cls(o).startsWith('Build_'));
  const ext = [0, 1, 2].map((a) => { const v = built.map((o) => posM(o)[a]); return v.length ? [Math.round(Math.min(...v)), Math.round(Math.max(...v))] : []; });
  const where = {
    hubM: hub ? posM(hub) : null, playerM: me ? posM(me) : null, extentM: { x: ext[0], y: ext[1], z: ext[2] },
    visitedAreas: (val(ps, 'mVisitedAreas', []) || []).map((v) => leaf(v.pathName).replace(/^Area_|_C$/g, '')),
  };

  // --- machines: production, extraction, generators ---
  const machines = [];
  const power = { generators: {}, maxMW: 0, nowMW: 0, consumers: 0 };
  for (const o of built) {
    const c = cls(o), b = B[c];
    if (!b) continue;
    if (b.powerConsumption) power.consumers++;
    const clock = val(o, 'mCurrentPotential', 1) ?? 1, boost = val(o, 'mCurrentProductionBoost', 1) ?? 1, u = util(o);
    const m = { id: o.instanceName, tag: tags.get(o.instanceName) || null, class: c, name: b.displayName, pos: posM(o), clock, boost, util: Math.round(u * 1000) / 1000, in: [], out: [] };
    if (PRODUCTION.test(c)) {
      const rc = leaf(val(o, 'mCurrentRecipe', {})?.pathName);
      const r = R[rc];
      m.kind = 'production'; m.recipe = r?.displayName || (rc ? rc : null);
      if (r) {
        m.in = r.ingredients.map((x) => [iname(x.itemClassName), x.perMinute * clock, unit(x.itemClassName)]);
        m.out = r.products.map((x) => [iname(x.itemClassName), x.perMinute * clock * boost, unit(x.itemClassName)]);
      }
    } else if (b.extractionRatePerMin) {
      const nid = leaf(val(o, 'mExtractableResource', {})?.pathName), n = nodeById[nid], water = (nid || '').startsWith('FGWaterVolume');
      const item = n ? n.resourceClass : water ? 'Desc_Water_C' : null;
      const rate = b.extractionRatePerMin * (n ? PURITY[n.purity] || 1 : 1) * clock;
      m.kind = 'extraction'; m.node = nid || null; m.purity = n?.purity || (water ? null : '?');
      m.recipe = item ? `${iname(item)}${n?.purity ? ` (${n.purity})` : ''}` : 'unknown node';
      if (item) m.out = [[iname(item), rate, unit(item)]];
    } else if (b.powerProduction) {
      const fc = leaf(val(o, 'mCurrentFuelClass', {})?.pathName);
      const f = (b.fuels || []).find((x) => x.fuel.itemClassName === fc) || (b.fuels || [])[0];
      m.kind = 'power'; m.recipe = f ? `${f.fuel.displayName}` : 'power';
      if (f) {
        m.in.push([f.fuel.displayName, f.fuel.perMinute * clock, f.fuel.unit === 'items' ? 'items' : 'm3']);
        if (f.supplemental) m.in.push([f.supplemental.displayName, f.supplemental.perMinute * clock, 'm3']);
      }
      m.mw = b.powerProduction * clock;
      power.generators[b.displayName] = (power.generators[b.displayName] || 0) + 1;
      power.maxMW += m.mw; power.nowMW += m.mw * (f ? u : 1);
    } else continue;
    machines.push(m);
  }
  power.maxMW = Math.round(power.maxMW); power.nowMW = Math.round(power.nowMW);

  // --- item balance ---
  const bal = new Map();
  const row = (item, unitName) => { if (!bal.has(item)) bal.set(item, { item, unit: unitName, madeMax: 0, madeNow: 0, usedMax: 0, usedNow: 0, makers: 0, users: 0 }); return bal.get(item); };
  for (const m of machines) {
    for (const [it, r, un] of m.out) { const x = row(it, un); x.madeMax += r; x.madeNow += r * m.util; x.makers++; }
    for (const [it, r, un] of m.in) { const x = row(it, un); x.usedMax += r; x.usedNow += r * m.util; x.users++; }
  }
  const rd = (v) => Math.round(v * 10) / 10;
  const balance = [...bal.values()].map((x) => ({ ...x, madeMax: rd(x.madeMax), madeNow: rd(x.madeNow), usedMax: rd(x.usedMax), usedNow: rd(x.usedNow),
    netNow: rd(x.madeNow - x.usedNow), sink: I[Object.keys(I).find((k) => I[k].displayName === x.item)]?.sinkPoints || 0 }))
    .sort((a, b) => b.madeNow * (b.sink || 1) - a.madeNow * (a.sink || 1));

  // --- inventory: storage (containers, HUB, depot, stations, fluid buffers) and machine buffers ---
  const fluidOf = new Map();   // member instanceName -> fluid display name, from the pipe networks
  for (const n of objs.filter((o) => cls(o) === 'FGPipeNetwork')) {
    const f = iname(leaf(val(n, 'mFluidDescriptor', {})?.pathName));
    for (const m of val(n, 'mFluidIntegrantScriptInterfaces', []) || []) if (m?.pathName) fluidOf.set(/\.Build_[^.]*$/.test(m.pathName) ? m.pathName : owner(m.pathName), f);
  }
  const containers = [], totals = new Map();
  const addTot = (item, n, k) => { if (!totals.has(item)) totals.set(item, { item, stored: 0, inMachines: 0, places: 0 }); const t = totals.get(item); t[k] += n; if (k === 'stored') t.places++; };
  const ids = new Set(machines.map((m) => m.id));
  for (const o of built) {
    const c = cls(o);
    const isStore = STORAGE.test(c), isMachine = ids.has(o.instanceName);
    if (!isStore && !isMachine) continue;
    const items = {}, inBuf = {}, outBuf = {};
    for (const comp of children.get(o.instanceName) || []) {
      if (cls(comp) !== 'FGInventoryComponent' || /InventoryPotential$/.test(comp.instanceName)) continue;
      const side = /OutputInventory$/.test(comp.instanceName) ? outBuf : inBuf;
      for (const [k, v] of Object.entries(stacks(comp, I, iname))) { items[k] = (items[k] || 0) + v; side[k] = (side[k] || 0) + v; }
    }
    if (/Tank_C$/.test(c)) {
      const vol = val(o, 'mFluidBox', {})?.value ?? val(o, 'mFluidBox', 0);
      const f = fluidOf.get(o.instanceName) || 'fluid';
      if (+vol > 0) items[f] = (items[f] || 0) + Math.round(+vol * 10) / 10;
    }
    if (isStore) {
      const name = c === 'Build_StorageIntegrated_C' ? 'HUB storage' : B[c]?.displayName || c.replace(/^Build_|_C$/g, '');
      containers.push({ id: o.instanceName, tag: tags.get(o.instanceName) || null, class: c, name, pos: posM(o), items });
      for (const [k, v] of Object.entries(items)) addTot(k, v, 'stored');
    } else {
      const m = machines.find((x) => x.id === o.instanceName);
      m.buffer = items; m.inBuf = inBuf; m.outBuf = outBuf;
      for (const [k, v] of Object.entries(items)) addTot(k, v, 'inMachines');
    }
  }
  const inventory = { containers, totals: [...totals.values()].map((t) => ({ ...t, stored: rd(t.stored), inMachines: rd(t.inMachines) })).sort((a, b) => b.stored - a.stored) };

  // --- fluid networks: what each pipe network can supply and what its machines want (max rates, m3/min) ---
  const netOf = new Map(), fluidNetworks = [];
  for (const n of objs.filter((o) => cls(o) === 'FGPipeNetwork')) {
    const fluid = iname(leaf(val(n, 'mFluidDescriptor', {})?.pathName));
    const members = new Set();
    for (const x of val(n, 'mFluidIntegrantScriptInterfaces', []) || []) if (x?.pathName) members.add(/\.Build_[^.]*$/.test(x.pathName) ? x.pathName : owner(x.pathName));
    const ms = machines.filter((m) => members.has(m.id));
    if (!ms.length) continue;
    const name = (m) => m.tag || m.id, ex = ms.filter((m) => m.kind === 'extraction').map(name).sort();
    const id = `${fluid} pipe of ${ex[0] || ms.map(name).sort()[0]}`;   // named after its first extractor, else its first machine
    const supply = ms.reduce((a, m) => a + m.out.filter(([it]) => it === fluid).reduce((x, [, r]) => x + r, 0), 0);
    const demand = ms.reduce((a, m) => a + m.in.filter(([it]) => it === fluid).reduce((x, [, r]) => x + r, 0), 0);
    for (const m of ms) netOf.set(m.id, id);
    fluidNetworks.push({ id, fluid, supply: rd(supply), demand: rd(demand), short: rd(Math.max(0, demand - supply)), pipes: [...members].filter((x) => /Build_Pipeline(Mk2)?_C/.test(x)).length,
      machines: ms.map((m) => m.tag || m.id) });
  }
  // --- why a machine is below full speed: output full (nothing takes it), starved of an input, or partial ---
  const stackOf = (it) => I[Object.keys(I).find((k) => I[k].displayName === it)]?.stackSize || 100;
  for (const m of machines) {
    m.network = netOf.get(m.id) || null;
    const ib = m.inBuf || {}, ob = m.outBuf || {}, fluid = (u) => u === 'm3';
    const full = m.out.filter(([it, , u]) => (ob[it] || 0) >= (fluid(u) ? 45 : stackOf(it) * 0.95)).map(([it]) => it);
    const empty = m.in.filter(([it, , u]) => (ib[it] || 0) < (fluid(u) ? 5 : 1)).map(([it]) => it);   // fluid buffers hold 50 m3
    const net = fluidNetworks.find((n) => n.id === m.network);
    if (m.util >= 0.95) m.state = 'running';
    else if (m.kind === 'power') {
      const why = !net || !empty.includes(net.fluid) ? '' : net.supply === 0 ? ' (no extractor on its pipe)'
        : net.short > 0 ? ` (${net.id} supplies ${net.supply} of ${net.demand} m3/min)` : '';
      m.state = empty.length ? `starved: ${empty.join(', ')}${why}` : 'partial: power demand or uneven supply';
    }
    else if (full.length) m.state = `output full: ${full.join(', ')}`;
    else if (empty.length) m.state = `starved: ${empty.join(', ')}`;
    else m.state = m.kind === 'extraction' ? 'partial: output belt or pipe limited' : 'partial: inputs arrive slower than it uses them';
    if (m.kind === 'power' && !m.network && m.in.some(([, , u]) => u === 'm3') && m.state.startsWith('starved')) m.state += ' (no pipe network)';
  }

  // --- factories: buildings joined by belts and pipes (union-find over connection components) ---
  const parent = new Map();
  const find = (x) => { let r = x; while (parent.get(r) !== r) r = parent.get(r); let y = x; while (parent.get(y) !== r) { const n = parent.get(y); parent.set(y, r); y = n; } return r; };
  const join = (a, b) => { for (const x of [a, b]) if (!parent.has(x)) parent.set(x, x); const ra = find(a), rb = find(b); if (ra !== rb) parent.set(ra, rb); };
  for (const o of objs) {
    if (!CONNECT.test(cls(o))) continue;
    const to = val(o, 'mConnectedComponent', null)?.pathName;
    if (to) join(owner(o.instanceName), owner(to));
  }
  const groups = new Map();
  for (const m of machines) { const r = parent.has(m.id) ? find(m.id) : m.id; if (!groups.has(r)) groups.set(r, []); groups.get(r).push(m); }
  const factories = [...groups.values()].filter((ms) => ms.length >= 2 || ms[0].kind === 'production').map((ms, i) => {
    const made = {}, used = {}, recipes = {};
    for (const m of ms) {
      recipes[m.recipe] = (recipes[m.recipe] || 0) + 1;
      for (const [it, r] of m.out) made[it] = (made[it] || 0) + r * m.util;
      for (const [it, r] of m.in) used[it] = (used[it] || 0) + r * m.util;
    }
    const sp = (it) => I[Object.keys(I).find((k) => I[k].displayName === it)]?.sinkPoints || 1;
    const net = (it) => made[it] - (used[it] || 0);
    const products = Object.keys(made).filter((it) => net(it) > Math.max(0.5, 0.05 * made[it])).sort((a, b) => (made[b] - (used[b] || 0)) * sp(b) - (made[a] - (used[a] || 0)) * sp(a));
    const inputs = Object.keys(used).filter((it) => used[it] - (made[it] || 0) > Math.max(0.5, 0.05 * used[it]));
    const cx = ms.reduce((a, m) => a + m.pos[0], 0) / ms.length, cy = ms.reduce((a, m) => a + m.pos[1], 0) / ms.length, cz = ms.reduce((a, m) => a + m.pos[2], 0) / ms.length;
    const gens = ms.filter((m) => m.kind === 'power');
    const name = products.slice(0, 2).join(' + ') || (gens.length ? `Power: ${gens.length} x ${gens[0].name}, ${rd(gens.reduce((a, m) => a + m.mw * m.util, 0))} MW` : ms[0].recipe);
    return { id: `F${i + 1}`, name, machines: ms.map((m) => m.id), recipes,
      products: products.map((it) => [it, rd(made[it] - (used[it] || 0))]), inputs: inputs.map((it) => [it, rd(used[it] - (made[it] || 0))]),
      center: [rd(cx), rd(cy), rd(cz)], util: rd(ms.reduce((a, m) => a + m.util, 0) / ms.length * 100) };
  }).sort((a, b) => b.machines.length - a.machines.length).map((f, i) => ({ ...f, id: `F${i + 1}` }));

  const mods = (h.modMetadata?.Mods || []).map((x) => `${x.Name} ${x.Version}`);
  return {
    header: { file: path.basename(ctx.file), session: h.sessionName, saved: saveTime(h.saveDateTime), play: hms(h.playDurationSeconds), playSeconds: h.playDurationSeconds,
      saveVersion: h.saveVersion, build: h.buildVersion, gameDataBuild: gd.build, modded: !!h.isModdedSave, mods, advancedGameSettings: !!h.creativeModeEnabled },
    unlocks, where, power, machines, balance, inventory, factories, fluidNetworks,
  };
}
