// What a generated blueprint holds, read back from the files (parse only; nothing in them is run): class counts per file,
// and every machine with a recipe (its recipe path and clock). Used by check-p1.py to check the written blueprints
// independently of tile-bp's own summary.
// Usage: node studies/bp-dump.mjs <bp-dir | file.sbp> ...   (prints JSON: {files: {name: {classes, machines}}})
import fs from 'node:fs';
import path from 'node:path';
import { Parser } from '../../bp-lab/node_modules/@etothepii/satisfactory-file-parser/build/index.js';   // resolved from this file

const files = [];
for (const a of process.argv.slice(2)) {
  if (fs.statSync(a).isDirectory()) files.push(...fs.readdirSync(a).filter((f) => f.endsWith('.sbp')).sort().map((f) => path.join(a, f)));
  else files.push(a);
}
if (!files.length) { console.error('usage: node studies/bp-dump.mjs <bp-dir | file.sbp> ...'); process.exit(2); }
const out = {};
for (const f of files) {
  const cfg = f.replace(/\.sbp$/, '.sbpcfg');
  const bp = Parser.ParseBlueprintFiles('x', new Uint8Array(fs.readFileSync(f)).buffer, new Uint8Array(fs.readFileSync(cfg)).buffer);
  const classes = {}, machines = [];
  for (const o of bp.objects) {
    if (o.type !== 'SaveEntity') continue;
    const cls = o.typePath.split('.').pop();
    classes[cls] = (classes[cls] ?? 0) + 1;
    const rp = o.properties?.mCurrentRecipe?.value?.pathName;
    if (rp) machines.push({ class: cls, recipe: rp, clock: o.properties?.mCurrentPotential?.value ?? 1 });
  }
  out[path.basename(f)] = { classes, machines };
}
console.log(JSON.stringify({ files: out }));
