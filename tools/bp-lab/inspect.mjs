// Usage: node inspect.mjs <dir-with-bp.sbp-and-bp.sbpcfg> [--dump]
import fs from 'node:fs';
import path from 'node:path';
import { Parser } from '@etothepii/satisfactory-file-parser';

const dir = process.argv[2];
const base = fs.readdirSync(dir).find(f => f.endsWith('.sbp')).slice(0, -4);
const sbp = new Uint8Array(fs.readFileSync(path.join(dir, base + '.sbp'))).buffer;
const cfg = new Uint8Array(fs.readFileSync(path.join(dir, base + '.sbpcfg'))).buffer;
const t0 = Date.now();
const bp = Parser.ParseBlueprintFiles(path.basename(dir), sbp, cfg);
const ms = Date.now() - t0;
const di = process.argv.indexOf('--dump');
if (di > 0) {
  const json = JSON.stringify(bp, (k, v) => typeof v === 'bigint' ? v.toString() : v, 1);
  if (process.argv[di + 1]) fs.writeFileSync(process.argv[di + 1], json); else process.stdout.write(json);
  process.exitCode = 0;
} else {
const objs = bp.objects ?? [];
const short = (p) => (p || '').split('.').pop();
const byClass = {};
for (const o of objs) { const c = short(o.typePath); byClass[c] = (byClass[c] || 0) + 1; }
const propNames = new Set();
for (const o of objs) for (const k of Object.keys(o.properties || {})) propNames.add(k);
console.log(JSON.stringify({
  dir: path.basename(dir), parseMs: ms,
  header: { dims: bp.header?.designerDimension, itemCosts: (bp.header?.itemCosts || []).length, recipes: (bp.header?.recipeReferences || []).length },
  config: { description: bp.config?.description?.slice(0, 80), iconID: bp.config?.iconID, color: bp.config?.color },
  objects: objs.length,
  topClasses: Object.entries(byClass).sort((a, b) => b[1] - a[1]).slice(0, 12),
  hasCustomization: propNames.has('mCustomizationData'),
  interestingProps: [...propNames].filter(n => /Custom|Sign|Text|Color|Light|Swatch|Pattern|Material|Recipe|Potential/i.test(n)),
}, null, 0));
}
