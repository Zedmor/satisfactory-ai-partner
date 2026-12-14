// bp-kit.mjs: blueprint helpers for tile-bp.mjs (template library, cloning, v52 normalisation, connections, write/re-parse,
// connector geometry and verification). Templates are read only by path; nothing inside the downloads folders is executed.
import fs from 'node:fs';
import path from 'node:path';
import * as SFP from '../bp-lab/node_modules/@etothepii/satisfactory-file-parser/build/index.js';   // resolved from this file; run npm ci in tools/bp-lab

export const { Parser } = SFP;
export const PL = 'Persistent_Level';
export const PFX = 'Persistent_Level:PersistentLevel.';
export const short = (p) => (p || '').split('.').pop();
export const isEntity = (o) => o.type === 'SaveEntity';

// ---------------------------------------------------------------- geometry
export const quatYaw = (deg) => { const r = deg * Math.PI / 360; return { x: 0, y: 0, z: Math.sin(r), w: Math.cos(r) }; };
export const yawOf = (q) => Math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z)) * 180 / Math.PI;
export function qrot(q, [vx, vy, vz]) {
  const { x, y, z, w } = q;
  const tx = 2 * (y * vz - z * vy), ty = 2 * (z * vx - x * vz), tz = 2 * (x * vy - y * vx);
  return [vx + w * tx + (y * tz - z * ty), vy + w * ty + (z * tx - x * tz), vz + w * tz + (x * ty - y * tx)];
}
export const rot2 = (deg, [x, y]) => { const r = deg * Math.PI / 180, c = Math.cos(r), s = Math.sin(r); return [x * c - y * s, x * s + y * c]; };
export const ang = ([x, y]) => Math.atan2(y, x) * 180 / Math.PI;
export const add = (a, b) => a.map((v, i) => v + b[i]);
export const sub = (a, b) => a.map((v, i) => v - b[i]);
export const mul = (a, k) => a.map((v) => v * k);
export const len = (a) => Math.hypot(...a);
export const unit = (a) => { const l = len(a); return l > 1e-9 ? a.map((v) => v / l) : a.map(() => 0); };
export const dot = (a, b) => a.reduce((s, v, i) => s + v * b[i], 0);
export const round = (v, d = 3) => Math.round(v * 10 ** d) / 10 ** d;
export const norm360 = (d) => ((d % 360) + 360) % 360;
export const tr = (o) => { const t = o.transform.translation; return [t.x, t.y, t.z]; };
export const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
export const qmul = (a, b) => ({
  w: a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z, x: a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y,
  y: a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x, z: a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w,
});
export const qinv = (q) => ({ x: -q.x, y: -q.y, z: -q.z, w: q.w });
// Rotation whose local +X maps to ex and local +Y to ey (ex, ey orthonormal).
export function quatFromAxes(ex, ey) {
  const ez = cross(ex, ey);
  const m00 = ex[0], m10 = ex[1], m20 = ex[2], m01 = ey[0], m11 = ey[1], m21 = ey[2], m02 = ez[0], m12 = ez[1], m22 = ez[2];
  const t = m00 + m11 + m22;
  let q;
  if (t > 0) { const s = Math.sqrt(t + 1) * 2; q = { w: s / 4, x: (m21 - m12) / s, y: (m02 - m20) / s, z: (m10 - m01) / s }; }
  else if (m00 > m11 && m00 > m22) { const s = Math.sqrt(1 + m00 - m11 - m22) * 2; q = { w: (m21 - m12) / s, x: s / 4, y: (m01 + m10) / s, z: (m02 + m20) / s }; }
  else if (m11 > m22) { const s = Math.sqrt(1 + m11 - m00 - m22) * 2; q = { w: (m02 - m20) / s, x: (m01 + m10) / s, y: s / 4, z: (m12 + m21) / s }; }
  else { const s = Math.sqrt(1 + m22 - m00 - m11) * 2; q = { w: (m10 - m01) / s, x: (m02 + m20) / s, y: (m12 + m21) / s, z: s / 4 }; }
  const n = Math.hypot(q.x, q.y, q.z, q.w);
  return { x: q.x / n, y: q.y / n, z: q.z / n, w: q.w / n };
}

// ---------------------------------------------------------------- JSON clone that survives BigInt
const enc = (k, v) => (typeof v === 'bigint' ? { __big: v.toString() } : v);
const dec = (k, v) => (v && typeof v === 'object' && '__big' in v && Object.keys(v).length === 1 ? BigInt(v.__big) : v);
export const jclone = (o) => JSON.parse(JSON.stringify(o, enc), dec);

// ---------------------------------------------------------------- files
export function loadBlueprint(sbpPath, cfgPath, name) {
  return Parser.ParseBlueprintFiles(name ?? path.basename(sbpPath, '.sbp'),
    new Uint8Array(fs.readFileSync(sbpPath)).buffer, new Uint8Array(fs.readFileSync(cfgPath)).buffer, { throwErrors: true });
}
export function writeBlueprint(bp, dir, name) {
  fs.mkdirSync(dir, { recursive: true });
  let head; const chunks = [];
  const s = Parser.WriteBlueprintFiles(bp, (h) => { head = h; }, (c) => { chunks.push(c); });
  const sbp = path.join(dir, name + '.sbp'), cfg = path.join(dir, name + '.sbpcfg');
  fs.writeFileSync(sbp, Buffer.concat([Buffer.from(head), ...chunks.map((c) => Buffer.from(c))]));
  fs.writeFileSync(cfg, Buffer.from(s.configFileBinary));
  return { sbp, cfg, bytes: fs.statSync(sbp).size + fs.statSync(cfg).size };
}

// ---------------------------------------------------------------- property shapes (copied from template objects)
export const objRef = (pathName) => ({ levelName: pathName && pathName.startsWith(PFX) ? PL : '', pathName: pathName ?? '' });
export const objProp = (name, pathName) => ({ type: 'ObjectProperty', name, propertyTagType: { name: 'ObjectProperty', children: [] }, value: objRef(pathName) });
export const floatProp = (name, value) => ({ type: 'FloatProperty', name, propertyTagType: { name: 'FloatProperty', children: [] }, value });
export const objArrayProp = (name, paths) => ({ type: 'ArrayProperty', name, propertyTagType: { name: 'ArrayProperty', children: [{ name: 'ObjectProperty', children: [] }] }, values: paths.map(objRef) });
export const vecStruct = (name, v) => ({ type: 'StructProperty', name, propertyTagType: { name: 'StructProperty', children: [{ name: 'Vector', children: [] }] }, value: { x: v[0], y: v[1], z: v[2] } });
export const quatStruct = (name, q) => ({ type: 'StructProperty', name, propertyTagType: { name: 'StructProperty', children: [{ name: 'Quat', children: [] }] }, value: { ...q } });

// ---------------------------------------------------------------- v36/v46 -> v52 normalisation
// v36 inventory items carry legacyItemStateActor; the v52 writer expects itemState (FGDynamicStruct). Empty stacks only.
export function migrateLegacy(o) {
  let n = 0;
  const walk = (v) => {
    if (!v || typeof v !== 'object') return;
    if ('itemReference' in v && 'legacyItemStateActor' in v && !('itemState' in v)) {
      delete v.legacyItemStateActor; v.itemState = { hasValidStruct: false }; n++;
    }
    for (const k of Object.keys(v)) walk(v[k]);
  };
  walk(o.properties);
  return n;
}
// Arrays of structs carry an inner tag whose size the parser writes verbatim (save versions < 53). Recompute it for the
// output version, otherwise objects cloned from older templates (floats, legacy items) would carry a wrong size.
export function structArraySize(prop, saveVersion) {
  const w = new SFP.ContextWriter(SFP.Alignment.LITTLE_ENDIAN);
  w.context = { saveVersion: SFP.HierarchyVersion.CreateOnHeader(saveVersion), blueprintConfigVersion: 0 };
  const t = prop.propertyTagType.children[0].children[0].name;
  for (const v of prop.values) SFP.StructProperty.SerializeValue(w, t, v);
  return w.getBufferPosition();
}
export function forEachStructArray(props, fn) {
  for (const p of Object.values(props ?? {})) {
    if (Array.isArray(p)) { for (const q of p) forEachStructArray({ q }, fn); continue; }
    if (p?.type === 'ArrayProperty' && p.structTag) { for (const v of p.values) forEachStructArray(v.properties, fn); fn(p); }
    else if (p?.type === 'StructProperty' && p.value?.properties) forEachStructArray(p.value.properties, fn);
  }
}
export function fixStructSizes(objects, saveVersion) {
  let fixed = 0;
  for (const o of objects) forEachStructArray(o.properties, (p) => { const s = structArraySize(p, saveVersion); if (s !== p.structTag.binarySize) { p.structTag.binarySize = s; fixed++; } });
  return fixed;
}

// ---------------------------------------------------------------- template library
export class TemplateLib {
  // Templates are parsed on first use (lib.bps[id]); `ids` are loaded up front.
  constructor(root, ids = []) {
    this.root = root;
    const loaded = {};
    const load = (id) => { const d = path.join(root, `scim-${id}`); return loadBlueprint(path.join(d, 'bp.sbp'), path.join(d, 'bp.sbpcfg'), `scim-${id}`); };
    this.bps = new Proxy(loaded, { get: (t, id) => (typeof id !== 'string' ? undefined : (t[id] ??= load(id))) });
    for (const id of ids) void this.bps[id];
    this.cache = new Map();
  }
  get loaded() { return Object.keys(this.bps); }
  // First entity of class `cls` in the first template (by preference) that has one and passes `pred`.
  get(cls, sources, pred = () => true) {
    const key = cls + '|' + sources.join(',') + '|' + pred.toString();
    if (this.cache.has(key)) return this.cache.get(key);
    for (const id of sources) {
      const bp = this.bps[id];
      const e = bp.objects.find((o) => isEntity(o) && short(o.typePath) === cls && pred(o, bp));
      if (!e) continue;
      const comps = (e.components ?? []).map((r) => bp.objects.find((o) => o.instanceName === r.pathName)).filter(Boolean);
      const t = { cls, id, saveVersion: bp.header.saveVersion, entity: jclone(e), comps: jclone(comps) };
      this.cache.set(key, t);
      return t;
    }
    throw new Error(`template missing: ${cls} in ${sources.join(',')}`);
  }
  // The entity with this instance name in template `id` (for owned entities such as a station's integrated track).
  byName(id, instanceName) {
    const key = id + '#' + instanceName;
    if (this.cache.has(key)) return this.cache.get(key);
    const bp = this.bps[id];
    const e = bp.objects.find((o) => o.instanceName === instanceName);
    if (!e) throw new Error(`template missing: ${instanceName} in ${id}`);
    const comps = (e.components ?? []).map((r) => bp.objects.find((o) => o.instanceName === r.pathName)).filter(Boolean);
    const t = { cls: short(e.typePath), id, saveVersion: bp.header.saveVersion, entity: jclone(e), comps: jclone(comps) };
    this.cache.set(key, t);
    return t;
  }
  // A non-entity object (e.g. RailroadSubsystem power component) copied from template `id`.
  object(id, pred) {
    const o = this.bps[id].objects.find(pred);
    if (!o) throw new Error(`template object missing in ${id}`);
    return jclone(o);
  }
}

// ---------------------------------------------------------------- object factory
// A handle is { e: entity, c: { compName: componentObject }, cls, src }. Instance names are unique per run (global seq).
export class Factory {
  constructor(seqStart = 2000000000) { this.seq = seqStart; this.warnings = []; }
  clone(tpl, translation, rotation) {
    const newName = `${PFX}${tpl.cls}_${this.seq++}`;
    const old = tpl.entity.instanceName;
    let s = JSON.stringify([tpl.entity, ...tpl.comps], enc);
    s = s.split(old + '"').join(newName + '"').split(old + '.').join(newName + '.');
    const [e, ...comps] = JSON.parse(s, dec);
    e.transform = { rotation: rotation ?? { x: 0, y: 0, z: 0, w: 1 }, translation: { x: translation[0], y: translation[1], z: translation[2] }, scale3d: { x: 1, y: 1, z: 1 } };
    e.components = comps.map((c) => ({ levelName: PL, pathName: c.instanceName }));
    const h = { e, c: {}, cls: tpl.cls, src: tpl.id, all: [e, ...comps] };
    for (const c of comps) h.c[c.instanceName.slice(newName.length + 1)] = c;
    for (const o of h.all) { migrateLegacy(o); this.scrub(o, newName); }
    return h;
  }
  // Remove every reference to objects outside this clone (template neighbours). Self references are kept.
  scrub(o, own) {
    const p = o.properties ?? {};
    const ext = (r) => r && typeof r.pathName === 'string' && r.pathName.startsWith(PFX) && !(r.pathName === own || r.pathName.startsWith(own + '.'));
    if (p.mConnectedComponent && ext(p.mConnectedComponent.value)) delete p.mConnectedComponent;
    if (p.mWires) delete p.mWires;
    // rail links (track connections, platform chain, station -> own integrated track, rail power) are rebuilt by the caller
    for (const k of ['mConnectedComponents', 'mConnectedTo', 'mHiddenConnections', 'mRailroadTrack', 'mRailroadTrackConnection']) if (p[k]) delete p[k];
    if (p.mSnappedPassthroughs) p.mSnappedPassthroughs.values = p.mSnappedPassthroughs.values.map(() => objRef(''));
    for (const k of ['mBottomSnappedConnection', 'mTopSnappedConnection']) if (p[k]) delete p[k];
    if (o.specialProperties?.type === 'PowerLineSpecialProperties') { o.specialProperties.source = objRef(''); o.specialProperties.target = objRef(''); }
    // Anything else external is unexpected: clear it and warn.
    const walk = (v, where) => {
      if (!v || typeof v !== 'object') return;
      if ('pathName' in v && 'levelName' in v) { if (ext(v)) { this.warnings.push(`cleared external ref ${where} -> ${v.pathName}`); v.pathName = ''; v.levelName = ''; } return; }
      for (const k of Object.keys(v)) walk(v[k], where + '.' + k);
    };
    walk(o.properties, short(o.instanceName));
  }
  // Clone an entity that owns a second entity (station/platform + its integrated track): the owned one keeps its
  // transform relative to the owner. Returns [ownerHandle, ownedHandle]; links between them are left to the caller.
  cloneGroup(tplOwner, tplOwned, translation, rotation) {
    const a = this.clone(tplOwner, translation, rotation);
    const P0 = tr(tplOwner.entity), q0 = tplOwner.entity.transform.rotation, P1 = tr(tplOwned.entity), q1 = tplOwned.entity.transform.rotation;
    const rel = qrot(qinv(q0), sub(P1, P0)), relQ = qmul(qinv(q0), q1);
    const q = rotation ?? { x: 0, y: 0, z: 0, w: 1 };
    const b = this.clone(tplOwned, add(translation, qrot(q, rel)), qmul(q, relQ));
    return [a, b];
  }
}
// Empty every inventory stack (template items, power shards) so a clone carries no items.
export function emptyInventories(h) {
  let n = 0;
  for (const o of h.all) for (const v of o.properties?.mInventoryStacks?.values ?? []) {
    const it = v.properties?.Item?.value;
    if (it?.itemReference?.pathName) { it.itemReference = { levelName: '', pathName: '' }; it.itemState = { hasValidStruct: false }; n++; }
    if (v.properties?.NumItems) v.properties.NumItems.value = 0;
  }
  return n;
}

// ---------------------------------------------------------------- connections
export function connect(ha, ca, hb, cb) {
  const A = ha.c[ca], Bc = hb.c[cb];
  if (!A || !Bc) throw new Error(`connect: missing component ${short(ha.e.instanceName)}.${ca} or ${short(hb.e.instanceName)}.${cb}`);
  A.properties.mConnectedComponent = objProp('mConnectedComponent', Bc.instanceName);
  Bc.properties.mConnectedComponent = objProp('mConnectedComponent', A.instanceName);
}
export function addWire(comp, lineName) {
  const p = comp.properties;
  if (!p.mWires) p.mWires = objArrayProp('mWires', []);
  p.mWires.values.push(objRef(lineName));
}
export const powerComp = (h) => Object.entries(h.c).find(([, c]) => short(c.typePath) === 'FGPowerConnectionComponent')?.[0];
const pushRef = (comp, prop, target) => {
  const p = comp.properties;
  if (!p[prop]) p[prop] = objArrayProp(prop, []);
  if (!p[prop].values.some((v) => v.pathName === target)) p[prop].values.push(objRef(target));
};
// rail track ends: FGRailroadTrackConnectionComponent.mConnectedComponents (array, symmetric)
export function linkTrack(compA, compB) { pushRef(compA, 'mConnectedComponents', compB.instanceName); pushRef(compB, 'mConnectedComponents', compA.instanceName); }
// station/platform chain: FGTrainPlatformConnection.mConnectedTo (symmetric)
export function linkPlatforms(compA, compB) {
  compA.properties.mConnectedTo = objProp('mConnectedTo', compB.instanceName);
  compB.properties.mConnectedTo = objProp('mConnectedTo', compA.instanceName);
}
export function hiddenLink(compA, compB) { pushRef(compA, 'mHiddenConnections', compB.instanceName); pushRef(compB, 'mHiddenConnections', compA.instanceName); }
// Level objects a blueprint may reference without containing their owner (the game exports these itself).
export const RAIL_SUBSYSTEM = PFX + 'RailroadSubsystem';

// ---------------------------------------------------------------- blueprint assembly
export function makeBlueprint(base, name, objects, dims, description, extraRecipes = []) {
  const recipes = new Map();
  for (const o of objects) { const r = o.properties?.mBuiltWithRecipe?.value?.pathName; if (r) recipes.set(r, { levelName: '', pathName: r }); }
  for (const r of extraRecipes) recipes.set(r, { levelName: '', pathName: r });
  const ents = objects.filter(isEntity), comps = objects.filter((o) => !isEntity(o));
  return {
    name, compressionInfo: jclone(base.compressionInfo),
    header: { ...jclone(base.header), designerDimension: { x: dims[0], y: dims[1], z: dims[2] }, recipeReferences: [...recipes.values()], itemCosts: [] },
    config: { ...jclone(base.config), description },
    objects: [...ents, ...comps],
  };
}

// ---------------------------------------------------------------- verification helpers (operate on parsed objects)
export function refIndex(objects) {
  const by = new Map();
  for (const o of objects) by.set(o.instanceName, o);
  return by;
}
// Every object reference into the level must resolve inside the same blueprint; connections and wires must be symmetric.
export function checkReferences(objects) {
  const by = refIndex(objects), errors = [], stats = { conveyorLinks: 0, wires: 0, snaps: 0 };
  const exists = (p) => by.has(p);
  for (const o of objects) {
    const p = o.properties ?? {};
    const cc = p.mConnectedComponent?.value?.pathName;
    if (cc) {
      stats.conveyorLinks++;
      if (!exists(cc)) errors.push(`${short(o.instanceName)} mConnectedComponent -> missing ${cc}`);
      else if (by.get(cc).properties?.mConnectedComponent?.value?.pathName !== o.instanceName) errors.push(`asymmetric connection ${o.instanceName} -> ${cc}`);
    }
    for (const w of p.mWires?.values ?? []) {
      stats.wires++;
      const L = by.get(w.pathName);
      if (!L) { errors.push(`${short(o.instanceName)} mWires -> missing ${w.pathName}`); continue; }
      const sp = L.specialProperties;
      if (sp?.source?.pathName !== o.instanceName && sp?.target?.pathName !== o.instanceName) errors.push(`wire ${short(L.instanceName)} does not end at ${o.instanceName}`);
    }
    if (o.specialProperties?.type === 'PowerLineSpecialProperties') {
      for (const k of ['source', 'target']) {
        const t = o.specialProperties[k]?.pathName;
        if (!t || !exists(t)) { errors.push(`power line ${short(o.instanceName)} ${k} -> missing ${t}`); continue; }
        if (!(by.get(t).properties?.mWires?.values ?? []).some((v) => v.pathName === o.instanceName)) errors.push(`power line ${short(o.instanceName)} not listed in ${t}.mWires`);
      }
    }
    for (const v of p.mSnappedPassthroughs?.values ?? []) if (v.pathName) { stats.snaps++; if (!exists(v.pathName)) errors.push(`${short(o.instanceName)} mSnappedPassthroughs -> missing ${v.pathName}`); }
    for (const k of ['mBottomSnappedConnection', 'mTopSnappedConnection']) {
      const t = p[k]?.value?.pathName;
      if (t && !exists(t)) errors.push(`${short(o.instanceName)} ${k} -> missing ${t}`);
    }
    // rails: symmetric track links, platform chain, hidden (rail power) links; owned track and track-connection refs exist
    for (const k of ['mConnectedComponents', 'mHiddenConnections']) for (const v of p[k]?.values ?? []) {
      if (k === 'mConnectedComponents') stats.trackLinks = (stats.trackLinks ?? 0) + 1;
      if (!exists(v.pathName)) { errors.push(`${short(o.instanceName)} ${k} -> missing ${v.pathName}`); continue; }
      if (!(by.get(v.pathName).properties?.[k]?.values ?? []).some((w) => w.pathName === o.instanceName)) errors.push(`asymmetric ${k} ${o.instanceName} -> ${v.pathName}`);
    }
    const ct = p.mConnectedTo?.value?.pathName;
    if (ct) {
      stats.platformLinks = (stats.platformLinks ?? 0) + 1;
      if (!exists(ct)) errors.push(`${short(o.instanceName)} mConnectedTo -> missing ${ct}`);
      else if (by.get(ct).properties?.mConnectedTo?.value?.pathName !== o.instanceName) errors.push(`asymmetric platform link ${o.instanceName} -> ${ct}`);
    }
    for (const k of ['mRailroadTrack', 'mRailroadTrackConnection']) { const t = p[k]?.value?.pathName; if (t && !exists(t)) errors.push(`${short(o.instanceName)} ${k} -> missing ${t}`); }
    // component bookkeeping
    if (isEntity(o)) for (const c of o.components ?? []) {
      const co = by.get(c.pathName);
      if (!co) errors.push(`${short(o.instanceName)} lists missing component ${c.pathName}`);
      else if (co.parentEntityName !== o.instanceName) errors.push(`component ${c.pathName} has parent ${co.parentEntityName}`);
    }
    if (!isEntity(o) && !by.has(o.parentEntityName) && o.parentEntityName !== RAIL_SUBSYSTEM) errors.push(`orphan component ${o.instanceName}`);
    // any other level reference
    const walk = (v, where) => {
      if (!v || typeof v !== 'object') return;
      if ('pathName' in v && 'levelName' in v) { if (v.pathName.startsWith(PFX) && !exists(v.pathName)) errors.push(`${where} -> missing ${v.pathName}`); return; }
      for (const k of Object.keys(v)) walk(v[k], where + '.' + k);
    };
    walk(o.properties, short(o.instanceName));
  }
  return { errors, stats };
}
