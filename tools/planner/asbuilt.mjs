// As-built reader (gate G5): closes the loop between the model and what was actually built in the game.
// Usage:
//   node asbuilt.mjs <save.sav | blueprint.sbp> <report.json> [--layout layout.json [--tile L1-A1]]
// 1. Calibration: for every machine in the save (or blueprint), find the lift or belt attached to each port. Record its
//    position in the machine's own frame (yaw 0 = inputs on -Y). The medians become the measured PORTS table
//    (the same format layout.py uses) and feed calibration.json back into the model.
// 2. Diff (with --layout): align the model's machines (one tile, or a whole floor) to the as-built machines of the same
//    class. Try each 90-degree yaw and the best translation, then report missing machines, position errors, wrong recipes
//    and unconnected ports.
// Reading .sav uses Parser.ParseSave (not tested on a real save yet: no save on this machine); .sbp is tested.
import fs from 'node:fs';
import path from 'node:path';
import { Parser } from '../bp-lab/node_modules/@etothepii/satisfactory-file-parser/build/index.js';   // resolved from this file; run npm ci in tools/bp-lab

const [src, outPath] = process.argv.slice(2);
const arg = (k) => { const i = process.argv.indexOf('--' + k); return i > 0 ? process.argv[i + 1] : null; };
const MACHINE = { Build_SmelterMk1_C: 'Smelter', Build_ConstructorMk1_C: 'Constructor', Build_AssemblerMk1_C: 'Assembler', Build_FoundryMk1_C: 'Foundry', Build_ManufacturerMk1_C: 'Manufacturer' };

function loadObjects(file) {
  const buf = new Uint8Array(fs.readFileSync(file)).buffer;
  if (file.endsWith('.sav')) {
    const save = Parser.ParseSave(path.basename(file, '.sav'), buf);
    const levels = Array.isArray(save.levels) ? save.levels : Object.values(save.levels ?? {});
    return levels.flatMap(l => l.objects ?? []);
  }
  const cfg = file.replace(/\.sbp$/, '.sbpcfg');
  return Parser.ParseBlueprintFiles(path.basename(file, '.sbp'), buf, new Uint8Array(fs.readFileSync(cfg)).buffer).objects;
}

const objs = loadObjects(src);
const byName = new Map(objs.map(o => [o.instanceName, o]));
const cls = (o) => o.typePath.split('.').pop();
const yawOf = (q) => Math.atan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y * q.y + q.z * q.z));
const machines = objs.filter(o => o.type === 'SaveEntity' && MACHINE[cls(o)] && o.transform);

// ---------- 1. calibration: port attachment offsets in the machine frame ----------
const samples = {};
const portInfo = new Map();   // machine instanceName -> {port: connected?}
for (const m of machines) {
  const t = m.transform.translation, yaw = yawOf(m.transform.rotation), c = Math.cos(-yaw), s = Math.sin(-yaw);
  const ports = {};
  for (const comp of objs.filter(o => o.parentEntityName === m.instanceName && o.typePath.endsWith('FGFactoryConnectionComponent'))) {
    const port = comp.instanceName.split('.').pop();
    const ref = comp.properties?.mConnectedComponent?.value?.pathName;
    ports[port] = !!ref;
    if (!ref) continue;
    const other = byName.get(ref.split('.').slice(0, -1).join('.'));
    if (!other?.transform || !/ConveyorLift/.test(cls(other))) continue;   // lifts stand right at the port; belts' origins are their spline start
    // The lift actor sits at its input end. A drop lift into a machine input connects by its output end (ConveyorAny1),
    // which is the actor plus mTopTransform (local offset, yaw of the lift), so measure the end that touches the machine.
    let d = { ...other.transform.translation };
    if (ref.endsWith('.ConveyorAny1')) {
      const tt = other.properties?.mTopTransform?.value?.properties?.Translation?.value ?? { x: 0, y: 0, z: 0 };
      const ly = yawOf(other.transform.rotation), lc = Math.cos(ly), ls = Math.sin(ly);
      d = { x: d.x + tt.x * lc - tt.y * ls, y: d.y + tt.x * ls + tt.y * lc, z: d.z + tt.z };
    }
    const dx = (d.x - t.x) / 100, dy = (d.y - t.y) / 100;
    const key = `${MACHINE[cls(m)]}.${port}`;
    (samples[key] ??= []).push([+(dx * c - dy * s).toFixed(2), +(dx * s + dy * c).toFixed(2), +((d.z - t.z) / 100).toFixed(2)]);
  }
  portInfo.set(m.instanceName, ports);
}
const median = (a) => { const b = [...a].sort((x, y) => x - y); return b[Math.floor(b.length / 2)]; };
const ports = {};
for (const [key, list] of Object.entries(samples)) {
  const [mach, port] = key.split('.');
  (ports[mach] ??= {})[port] = { x: median(list.map(v => v[0])), y: median(list.map(v => v[1])), z: median(list.map(v => v[2])), n: list.length };
}
const report = { source: path.basename(src), objects: objs.length, machines: machines.length, calibration: { ports, note: 'median position of the lift attached to each port, in the machine frame (yaw 0, metres); compare with PORTS in layout.py' } };

// ---------- 2. diff against the model ----------
const layPath = arg('layout');
if (layPath) {
  const lay = JSON.parse(fs.readFileSync(layPath, 'utf8'));
  const tileId = arg('tile');
  const tile = tileId ? lay.tiles.find(t => t.id === tileId) : null;
  const model = tile ? tile.machines : lay.floors.flatMap(f => f.machines);
  const origin = tile ? [(tile.x0 + tile.x1) / 2, (tile.y0 + tile.y1) / 2] : [lay.building.length / 2, lay.building.width / 2];
  const M = model.map(m => ({ ...m, mx: m.x - origin[0], my: m.y - origin[1] }));
  const B = machines.map(o => ({ o, cls: cls(o), x: o.transform.translation.x / 100, y: o.transform.translation.y / 100, z: o.transform.translation.z / 100 }));
  let best = null;
  for (const rot of [0, 90, 180, 270]) {
    const r = rot * Math.PI / 180, c = Math.cos(r), s = Math.sin(r);
    const Mr = M.map(m => ({ ...m, rx: m.mx * c - m.my * s, ry: m.mx * s + m.my * c }));
    const anchor = Mr[0];
    for (const b of B.filter(b => b.cls === anchor.class)) {
      const tx = b.x - anchor.rx, ty = b.y - anchor.ry;
      let err = 0, found = 0; const pairs = [];
      const used = new Set();
      for (const m of Mr) {
        let bestB = null, bd = 1e9;
        for (const [k, bb] of B.entries()) {
          if (used.has(k) || bb.cls !== m.class) continue;
          const d = Math.hypot(bb.x - (m.rx + tx), bb.y - (m.ry + ty));
          if (d < bd) { bd = d; bestB = k; }
        }
        if (bestB !== null && bd < 3) { used.add(bestB); found++; err = Math.max(err, bd); pairs.push([m, B[bestB], bd]); }
      }
      if (!best || found > best.found || (found === best.found && err < best.err)) best = { rot, tx, ty, found, err, pairs };
    }
  }
  const rows = (best?.pairs ?? []).map(([m, b, d]) => {
    const pi = portInfo.get(b.o.instanceName) ?? {};
    const rec = b.o.properties?.mCurrentRecipe?.value?.pathName ?? '';
    return { tag: m.tag, class: m.class, posErrM: +d.toFixed(3), recipeOk: rec.endsWith('.' + m.recipe), portsConnected: Object.values(pi).filter(Boolean).length, ports: Object.keys(pi).length };
  });
  const nPorts = rows.reduce((a, r) => a + r.ports, 0), nConn = rows.reduce((a, r) => a + r.portsConnected, 0);
  report.diff = { layout: path.basename(layPath), tile: tileId, alignment: best ? { yawDeg: best.rot, translationM: [+best.tx.toFixed(2), +best.ty.toFixed(2)] } : null,
    machines: rows, missing: M.filter(m => !rows.find(r => r.tag === m.tag)).map(m => m.tag) };
  report.summary = { machinesModel: M.length, machinesFound: rows.length, maxPosErrM: +Math.max(0, ...rows.map(r => r.posErrM)).toFixed(3),
    meanPosErrM: rows.length ? +(rows.reduce((a, r) => a + r.posErrM, 0) / rows.length).toFixed(3) : null,
    recipesOk: rows.filter(r => r.recipeOk).length, portsConnectedPct: nPorts ? +(100 * nConn / nPorts).toFixed(1) : 0 };
}
fs.writeFileSync(outPath, JSON.stringify(report, null, 1));
console.log(JSON.stringify({ machines: report.machines, calibratedPorts: Object.fromEntries(Object.entries(ports).map(([k, v]) => [k, Object.keys(v).length])), summary: report.summary ?? null }));
