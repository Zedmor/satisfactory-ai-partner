// Wrap a functional blueprint module in a generated "style kit" shell.
// Usage: node shell.mjs <coreDir> <templateDirs(comma-separated)> <outDir> <kit.json>
// Pieces are cloned from real blueprints. Templates must share the core's save version or be older.
import fs from 'node:fs';
import path from 'node:path';
import { Parser } from '@etothepii/satisfactory-file-parser';

const [coreDir, tplDirs, outDir, kitPath] = process.argv.slice(2);
const findBase = (d) => fs.readdirSync(d).find(f => f.endsWith('.sbp')).slice(0, -4);
const load = (d) => { const b = findBase(d); return Parser.ParseBlueprintFiles(b,
  new Uint8Array(fs.readFileSync(path.join(d, b + '.sbp'))).buffer,
  new Uint8Array(fs.readFileSync(path.join(d, b + '.sbpcfg'))).buffer); };

const kit = JSON.parse(fs.readFileSync(kitPath, 'utf8'));
const core = load(coreDir);
const tpls = tplDirs.split(',').map(load);
const tplOf = (suffix) => {
  const o = tpls.flatMap(t => t.objects).find(o => o.typePath.endsWith(suffix));
  if (!o) throw new Error('template missing: ' + suffix);
  return o;
};
// Kit vocabulary mapped to building classes (see catalog.md).
const WALL = { Concrete: 'Build_Wall_Concrete_8x4_C', Window_01: 'Build_Wall_Concrete_8x4_Window_01_C',
  Window_04: 'Build_Wall_Concrete_8x4_Window_04_C', Gate: 'Build_Wall_Concrete_Gate_8x4_C', Ficsit: 'Build_Wall_8x4_02_C' };
const BAND = { Orange: 'Build_Wall_Orange_8x1_C', Concrete: 'Build_Wall_Concrete_8x1_C', Steel: 'Build_SteelWall_8x1_C' };
const FLOOR = { Concrete: 'Build_Foundation_Concrete_8x1_C', Asphalt: 'Build_Foundation_Asphalt_8x1_C' };
const SIGN = tplOf('Build_StandaloneWidgetSign_SmallVeryWide_C');

let seq = 2100000000;
const quatYaw = (deg) => { const r = deg * Math.PI / 360; return { x: 0, y: 0, z: Math.sin(r), w: Math.cos(r) }; };
function clone(t, x, y, z, yawDeg) {
  const o = structuredClone(t);
  const cls = o.typePath.split('.').pop();
  o.instanceName = `Persistent_Level:PersistentLevel.${cls}_${seq++}`;
  o.transform = { rotation: quatYaw(yawDeg), translation: { x, y, z }, scale3d: { x: 1, y: 1, z: 1 } };
  o.components = [];
  return o;
}
const hex = (h) => { const n = parseInt(String(h).replace('#', ''), 16); return { r: ((n >> 16) & 255) / 255, g: ((n >> 8) & 255) / 255, b: (n & 255) / 255, a: 1 }; };
function sign(x, y, z, yaw, name, label, fg, bg) {
  const o = clone(SIGN, x, y, z, yaw);
  const p = o.properties;
  for (const v of p.mPrefabTextElementSaveData?.values ?? []) {
    const el = v.properties.ElementName.value;
    if (el === 'Name') v.properties.Text.value = name;
    if (el === 'Label') v.properties.Text.value = label ?? '';
  }
  if (p.mForegroundColor) p.mForegroundColor.value = hex(fg);
  if (p.mBackgroundColor) p.mBackgroundColor.value = hex(bg);
  return o;
}

// Footprint from the core's actors, snapped out to the 8 m grid.
const acts = core.objects.filter(o => o.type === 'SaveEntity' && o.transform);
const xs = acts.map(o => o.transform.translation.x), ys = acts.map(o => o.transform.translation.y);
const snap = (v, up) => (up ? Math.ceil(v / 800) : Math.floor(v / 800)) * 800;
const X0 = snap(Math.min(...xs) - 1, false), X1 = snap(Math.max(...xs) + 1, true);
const Y0 = snap(Math.min(...ys) - 1, false), Y1 = snap(Math.max(...ys) + 1, true);
const added = [];

if (kit.floor && kit.floor !== 'none')
  for (let x = X0 + 400; x < X1; x += 800) for (let y = Y0 + 400; y < Y1; y += 800) added.push(clone(tplOf(FLOOR[kit.floor]), x, y, -50, 0));

// Faces: front (+Y, belt ports), back (-Y), sides (±X). Width runs along local X.
const faces = [
  { name: 'front', along: 'x', fixed: Y1, yaw: 180 }, { name: 'back', along: 'x', fixed: Y0, yaw: 0 },
  { name: 'sides', along: 'y', fixed: X0, yaw: 90 },  { name: 'sides', along: 'y', fixed: X1, yaw: 270 },
];
for (const f of faces) {
  const spec = kit.faces[f.name];
  const [a0, a1] = f.along === 'x' ? [X0, X1] : [Y0, Y1];
  let bay = 0;
  for (let a = a0 + 400; a < a1; a += 800, bay++) {
    const [x, y] = f.along === 'x' ? [a, f.fixed] : [f.fixed, a];
    const pick = (tier) => Array.isArray(tier) ? tier[bay % tier.length] : tier; // arrays alternate per bay
    for (const [tier, z] of [[spec.lower, 0], [spec.upper, 400]]) {
      const p = pick(tier);
      if (p && p !== 'open') added.push(clone(tplOf(WALL[p]), x, y, z, f.yaw));
    }
    if (kit.band && kit.band !== 'none') added.push(clone(tplOf(BAND[kit.band]), x, y, 800, f.yaw));
  }
}

// Pilasters: the core's own vertical painted beams (same save version), one at each 8 m joint.
if (kit.pilasters) {
  const beam = core.objects.find(o => o.typePath.endsWith('Build_Beam_Painted_C'));
  const pil = (x, y) => { const o = clone(beam, x, y, 0, 0); o.transform.rotation = structuredClone(beam.transform.rotation); o.properties.mLength.value = 900; added.push(o); };
  for (let x = X0 + 800; x < X1; x += 800) { pil(x, Y0 - 40); pil(x, Y1 + 40); }
  for (let y = Y0 + 800; y < Y1; y += 800) { pil(X0 - 40, y); pil(X1 + 40, y); }
}

// Signs on the front face.
const s = kit.signs ?? {};
const fy = Y1 + 15, fg = s.foreground ?? '#FF8C00', bg = s.background ?? '#0A0A0C';
// left and right as seen by a viewer on the road, facing the front (+Y) face: their left is +X.
const posX = (p) => p === 'left' ? X1 - 800 : p === 'right' ? X0 + 800 : (X0 + X1) / 2;
if (s.title) added.push(sign(posX(s.titlePosition), fy, s.titleHeight === 'mid' ? 500 : 820, 180, s.title, s.subtitle, fg, bg));
for (const t of s.portTags ?? []) added.push(sign(posX(t.position), fy, 330, 180, t.text, t.label, fg, bg));

// Header: add recipes needed by the new pieces.
const out = structuredClone(core);
out.objects = [...core.objects, ...added];
const refs = new Map(out.header.recipeReferences.map(r => [r.pathName, r]));
for (const o of added) { const r = o.properties?.mBuiltWithRecipe?.value; if (r?.pathName && !refs.has(r.pathName)) refs.set(r.pathName, { levelName: '', pathName: r.pathName }); }
out.header.recipeReferences = [...refs.values()];
const name = path.basename(outDir);
out.name = name;
out.config.description = `[AI partner bp-lab] ${s.title ?? name}${s.subtitle ? ' - ' + s.subtitle : ''}\nCore: SFS Foundry x3 (SCIM #10327). Generated shell (kit: ${kit.name ?? 'custom'}).\nRe-save in the Blueprint Designer to recalculate cost.`;

fs.mkdirSync(outDir, { recursive: true });
let head; const chunks = [];
const summary = Parser.WriteBlueprintFiles(out, h => { head = h; }, c => { chunks.push(c); });
fs.writeFileSync(path.join(outDir, `${name}.sbp`), Buffer.concat([Buffer.from(head), ...chunks.map(c => Buffer.from(c))]));
fs.writeFileSync(path.join(outDir, `${name}.sbpcfg`), Buffer.from(summary.configFileBinary));
const re = load(outDir);
const counts = {}; for (const o of added) { const c = o.typePath.split('.').pop(); counts[c] = (counts[c] || 0) + 1; }
const stats = { footprint_m: [(X1 - X0) / 100, (Y1 - Y0) / 100], height_m: 9, coreObjects: core.objects.length, addedPieces: added.length, addedByClass: counts, reparsedOk: re.objects.length === out.objects.length };
fs.writeFileSync(path.join(outDir, 'stats.json'), JSON.stringify(stats, null, 1));
console.log(JSON.stringify(stats));
