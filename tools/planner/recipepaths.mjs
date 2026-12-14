// Recipe asset paths for the blueprint writer and the layouts (recipe class -> /Game/FactoryGame/Recipes/<folder>/<Name>.<Name>_C).
// Usage: node recipepaths.mjs [--save <file.sav>] [--out recipe-paths.json] [--templates <downloads-dir>]
// The folder is not the machine's name for many recipes (Alclad Aluminum Sheet and Aluminum Ingot keep their old
// Constructor and Smelter folders, Alumina Solution sits under OilRefinery, Steel Ingot under Smelter), so the layouts
// look each recipe up here instead of inferring the folder (layout.recipe_path falls back to the inferred path with a warning).
// Sources, in order of precedence (a later source never overrides an earlier one):
//   1. the save (--save): every recipe path it references (machines' mCurrentRecipe, the recipe manager's available
//      recipes, schematics), so the paths of the game version the player runs;
//   2. the downloaded community templates (<repo>/downloads/scim-*/bp.sbp + bp.sbpcfg): every recipe path they reference;
//   3. references/satisfactory-logistics-map/gamedata/recipe_paths.json (a table of an earlier game version).
// Every file is untrusted data: it is only parsed, and every value must match the asset-path pattern and name its own key.
// The output holds recipe classes and paths only (no file path, no save name). Prints the counts per source.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(HERE, '../..');
const argv = process.argv.slice(2);
const opt = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
const OUT = opt('--out', path.join(HERE, 'recipe-paths.json'));
const DOWNLOADS = opt('--templates', process.env.SF_DOWNLOADS || path.join(ROOT, 'downloads'));
const REF = path.join(ROOT, 'references/satisfactory-logistics-map/gamedata/recipe_paths.json');
const PATTERN = /^\/Game\/FactoryGame\/Recipes\/[A-Za-z0-9_/]+\.(Recipe_\w+_C)$/;

// a path is accepted only when it matches the pattern and its file name is the class without _C
function check(p) {
  if (typeof p !== 'string' || p.length > 200) return null;
  const m = PATTERN.exec(p);
  if (!m) return null;
  const file = p.slice(p.lastIndexOf('/') + 1, p.lastIndexOf('.'));
  return file + '_C' === m[1] ? m[1] : null;
}

// every string anywhere in a parsed object that is a recipe path (bounded walk; parsed data only)
function collect(root, into) {
  const seen = new Set();
  const stack = [root];
  let n = 0;
  while (stack.length && n < 5e7) {
    const v = stack.pop(); n++;
    if (typeof v === 'string') {
      if (v.startsWith('/Game/FactoryGame/Recipes/')) { const k = check(v); if (k && !into.has(k)) into.set(k, v); }
      continue;
    }
    if (!v || typeof v !== 'object' || seen.has(v)) continue;
    seen.add(v);
    if (ArrayBuffer.isView(v) || v instanceof ArrayBuffer) continue;
    for (const k of Object.keys(v)) stack.push(v[k]);
  }
}

const sources = [];
const out = new Map();
function add(name, m) {
  let added = 0;
  for (const [k, v] of [...m.entries()].sort()) if (!out.has(k)) { out.set(k, v); added++; }
  sources.push({ source: name, found: m.size, added });
}

// 1. the save
const save = opt('--save', null);
if (save) {
  const { parseSave } = await import('./savelib.mjs');
  const ctx = parseSave(save);
  const m = new Map();
  for (const o of ctx.objs) collect(o.properties, m);
  add('save', m);
}
// 2. the templates
if (fs.existsSync(DOWNLOADS)) {
  const { loadBlueprint } = await import('./bp-kit.mjs');
  const m = new Map();
  let parsed = 0, failed = 0;
  for (const d of fs.readdirSync(DOWNLOADS).filter((d) => /^scim-\d+$/.test(d)).sort()) {
    const sbp = path.join(DOWNLOADS, d, 'bp.sbp'), cfg = path.join(DOWNLOADS, d, 'bp.sbpcfg');
    if (!fs.existsSync(sbp) || !fs.existsSync(cfg)) continue;
    try { const bp = loadBlueprint(sbp, cfg, d); for (const o of bp.objects) collect(o.properties, m); parsed++; }
    catch { failed++; }
  }
  add(`templates (${parsed} parsed${failed ? `, ${failed} unreadable` : ''})`, m);
}
// 3. the references table
if (fs.existsSync(REF)) {
  const t = JSON.parse(fs.readFileSync(REF, 'utf8'));
  const m = new Map();
  let rejected = 0;
  for (const [k, v] of Object.entries(t)) { const c = check(v); if (c && c === k) m.set(k, v); else rejected++; }
  add(`references table${rejected ? ` (${rejected} rejected)` : ''}`, m);
}
if (!out.size) { console.error('recipepaths: no recipe path found (no save, templates or references table)'); process.exit(1); }
const obj = Object.fromEntries([...out.entries()].sort(([a], [b]) => a.localeCompare(b)));
fs.writeFileSync(OUT, JSON.stringify(obj, null, 1) + '\n');
console.log(JSON.stringify({ written: path.relative(HERE, OUT) || OUT, recipes: out.size, sources }));
