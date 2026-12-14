// Catalogue of the building parts in a save or a blueprint: every buildable class, with its mod (the first folder of the
// asset path; "Game" is the base game), how many there are, the recipe it was built with, its colour swatch, and its grid
// (the most common spacing between two parts of the class lined up on an axis, which is usually the part's size).
// Use it to bring mod parts (Structural Solutions frames, beams, shutters; Factory Props) into the planner:
//   1. In the game, build one short row of each part you like (2-3 pieces snapped side by side, and stacked for walls).
//      In a Blueprint Designer is best: save that blueprint as a kit.
//   2. Copy the kit's .sbp and .sbpcfg to <repo>/downloads/scim-<kit>/bp.sbp and bp.sbpcfg (gitignored: personal use only).
//   3. node tools/planner/studies/mod-parts.mjs <kit.sbp | file.sav> [--mods-only] [--json out.json]
//   4. docs/17 "Mod parts" explains how a part becomes a planner role (wall, window, door, band, beam).
// The file is untrusted data: it is only parsed, never executed. Paths in the save are printed without the folder.
// Usage: node studies/mod-parts.mjs <file.sav | file.sbp> [--mods-only] [--json <out.json>]
import fs from 'node:fs';
import path from 'node:path';
import { Parser, parseSave } from '../savelib.mjs';

const argv = process.argv.slice(2);
const file = argv.find((a) => !a.startsWith('--') && argv[argv.indexOf(a) - 1] !== '--json');
const opt = (k) => (argv.includes(k) ? argv[argv.indexOf(k) + 1] : null);
if (!file) { console.error('usage: node studies/mod-parts.mjs <file.sav | file.sbp> [--mods-only] [--json out.json]'); process.exit(2); }
const modsOnly = argv.includes('--mods-only');

const short = (p) => (p || '').split('.').pop();
const mod = (p) => (p || '').split('/')[1] || '?';
const parts = new Map();   // class -> { mod, path, n, recipe, swatches, pos: [[x,y,z]] }
const note = (typePath, t, recipe, swatch) => {
  const c = short(typePath);
  if (!/^Build_/.test(c) && !/\/Build/.test(typePath || '')) return;   // buildables only (not subsystems, items, recipes)
  const e = parts.get(c) ?? { mod: mod(typePath), path: typePath, n: 0, recipe: null, swatches: {}, pos: [] };
  e.n++;
  if (recipe && !e.recipe) e.recipe = recipe;
  if (swatch) e.swatches[short(swatch)] = (e.swatches[short(swatch)] ?? 0) + 1;
  if (t && e.pos.length < 400) e.pos.push([t.x / 100, t.y / 100, t.z / 100]);
  parts.set(c, e);
};

if (/\.sbp$/i.test(file)) {
  const cfg = file.replace(/\.sbp$/i, '.sbpcfg');
  const bp = Parser.ParseBlueprintFiles('kit', new Uint8Array(fs.readFileSync(file)).buffer, fs.existsSync(cfg) ? new Uint8Array(fs.readFileSync(cfg)).buffer : undefined);
  for (const o of bp.objects) if (o.type === 'SaveEntity') {
    note(o.typePath, o.transform?.translation, o.properties?.mBuiltWithRecipe?.value?.pathName, o.properties?.mCustomizationData?.value?.properties?.SwatchDesc?.value?.pathName);
  }
} else {
  const ctx = parseSave(file);
  for (const o of ctx.objs) {
    if (o.type !== 'SaveEntity' || !/^\/[^/]+\/.*Build/.test(o.typePath || '')) continue;
    note(o.typePath, o.transform?.translation, o.properties?.mBuiltWithRecipe?.value?.pathName, o.properties?.mCustomizationData?.value?.properties?.SwatchDesc?.value?.pathName);
  }
  // 1.0 keeps walls, foundations, beams and other simple parts in the lightweight buildable list (one entry per class)
  for (const o of ctx.objs) for (const b of o.specialProperties?.buildables ?? []) {
    for (const i of b.instances ?? []) note(b.typeReference?.pathName, i.transform?.translation, i.usedRecipe?.pathName, i.usedSwatchSlot?.pathName);
  }
}

// grid: most common spacing between two parts of a class that share the other two coordinates (within 10 cm)
const grid = (pos) => {
  const out = [];
  for (let ax = 0; ax < 3; ax++) {
    const h = {};
    for (let i = 0; i < pos.length; i++) for (let j = i + 1; j < pos.length; j++) {
      const d = pos[j].map((v, k) => v - pos[i][k]);
      if ([0, 1, 2].every((k) => k === ax || Math.abs(d[k]) < 0.1) && Math.abs(d[ax]) > 0.2 && Math.abs(d[ax]) < 64) {
        const k = Math.round(Math.abs(d[ax]) * 2) / 2; h[k] = (h[k] ?? 0) + 1;
      }
    }
    const best = Object.entries(h).sort((a, b) => b[1] - a[1] || a[0] - b[0])[0];
    out.push(best ? +best[0] : null);
  }
  return out;
};

const rows = [...parts.entries()].filter(([, e]) => !modsOnly || e.mod !== 'Game').sort((a, b) => (a[1].mod === 'Game') - (b[1].mod === 'Game') || a[1].mod.localeCompare(b[1].mod) || b[1].n - a[1].n);
console.log(`# Building parts in ${path.basename(file)}\n`);
console.log('| Mod | Class | Count | Grid x / y / z (m) | Recipe | Colour swatches |');
console.log('|---|---|---|---|---|---|');
for (const [c, e] of rows) {
  const g = grid(e.pos).map((v) => (v === null ? '-' : v)).join(' / ');
  const sw = Object.entries(e.swatches).sort((a, b) => b[1] - a[1]).slice(0, 2).map(([k, n]) => `${k.replace(/^SwatchDesc_/, '').replace(/_C$/, '')} ${n}`).join(', ');
  console.log(`| ${e.mod === 'Game' ? 'base game' : e.mod} | ${c} | ${e.n} | ${g} | ${short(e.recipe) || '-'} | ${sw || '-'} |`);
}
const mods = [...new Set(rows.map(([, e]) => e.mod).filter((m) => m !== 'Game'))];
console.log(`\n${rows.length} classes${mods.length ? `; mods: ${mods.join(', ')}` : '; no mod parts'}. Grid is the usual spacing of the class in this file: build 2-3 in a row to get it.`);
if (opt('--json')) {
  fs.writeFileSync(opt('--json'), JSON.stringify(Object.fromEntries(rows.map(([c, e]) => [c, { mod: e.mod, path: e.path, count: e.n, recipe: e.recipe, gridM: grid(e.pos), swatches: e.swatches }])), null, 1));
  console.log(`wrote ${opt('--json')}`);
}
