// A single viewer export per named plan. Keep the generated geometry with its planner
// run and link just that export into the viewer, never the whole run or the save.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

function writeJSON(file, value) {
  const tmp = file + '.tmp-' + process.pid;
  fs.writeFileSync(tmp, JSON.stringify(value));
  fs.renameSync(tmp, file);
}

function link(target, dest) {
  const dir = path.dirname(dest);
  fs.mkdirSync(dir, { recursive: true });
  fs.symlinkSync(path.relative(dir, target), dest);
}

export function publishPlan(run, vrun, plan, model = null) {
  const { name, packages } = plan;
  if (!/^[\w.-]+$/.test(name) || name === '.' || name === '..') throw new Error('Invalid plan name');
  const root = fs.realpathSync(run);
  const out = path.join(root, 'viewer', name);
  const plans = path.join(fs.realpathSync(vrun), 'plans');
  const entry = path.join(plans, name);
  const assets = new Set();
  // Only the pairs on the issued list. Leave intermediate stamps and
  // commissioning logs in the planner run. The binary links use the same
  // octet-stream endpoint as the survey model and retain native download names.
  const binaries = new Map();
  if (plan.library?.dir === 'installed' && !plan.plannedUnlocks?.length) {
    for (const b of plan.library.list) {
      if (!/^HUB-[\w-]+\.sbp$/.test(b.file)) throw new Error('Unexpected issued blueprint filename');
      b.downloads = [b.file, b.file+'cfg'].map(filename => {
        const source = path.join(root, 'installed', filename);
        if (!fs.realpathSync(source).startsWith(root + path.sep) || !fs.statSync(source).isFile())
          throw new Error('Blueprint outside planner run');
        const href = 'blueprints/'+filename+'.bin';
        binaries.set(href,source);
        return {filename,href};
      });
    }
  }
  for (const p of packages) {
    for (const f of [...(p.files?.drawings || []), p.files?.review].filter(Boolean)) {
      // Only link selected field photos. Other commissioning records stay private.
      assets.add(path.dirname(f)==='commission' ? f : path.dirname(f));
    }
  }
  for (const f of plan.siteDrawings || []) assets.add(path.dirname(f) === '.' ? f : path.dirname(f));
  // Link CAD directories together with the images and models used by review.html.
  for (const rel of assets) {
    const src = path.resolve(root, rel);
    if (!/^(site-cad|(?:facilities|production)\/[\w.-]+\/cad|region-map\.png|commission\/[\w-]+\.png)$/.test(rel)
        || (rel.startsWith('commission/') && !fs.lstatSync(src).isFile())
        || !fs.realpathSync(src).startsWith(root + path.sep)) throw new Error('Invalid drawing path: ' + rel);
  }
  fs.mkdirSync(out, { recursive: true });
  fs.rmSync(path.join(out, 'files'), { recursive: true, force: true });
  for (const rel of assets) link(path.join(root, rel), path.join(out, 'files', rel));
  for (const [href,src] of binaries) link(src, path.join(out, 'files', href));
  if (model) {
    const source = fs.realpathSync(model);
    if (!plan.study || !source.endsWith('.glb') || !fs.statSync(source).isFile()) throw new Error('Expected a GLB study');
    link(source, path.join(out, 'files', 'model.bin'));
  }
  writeJSON(path.join(out, 'plan.json'), plan);

  const old = fs.lstatSync(entry, { throwIfNoEntry: false });
  if (old?.isDirectory()) {
    // The previous publisher wrote a standalone export here.
    if (!fs.existsSync(path.join(entry, 'plan.json')) || fs.readdirSync(entry).some(f => !['files', 'plan.json'].includes(f))) {
      throw new Error('Unrecognised viewer directory: ' + entry);
    }
    fs.rmSync(entry, { recursive: true });
  }
  if (!old?.isSymbolicLink() || path.resolve(plans, fs.readlinkSync(entry)) !== out) {
    const tmp = entry + '.tmp-' + process.pid;
    link(out, tmp);
    fs.renameSync(tmp, entry);
  }
  // Derive the index from the available exports, including plans published by other runs.
  const index = [];
  for (const id of fs.readdirSync(plans).sort()) {
    if (id.includes('.tmp-')) continue;
    const file = path.join(plans, id, 'plan.json');
    if (!fs.existsSync(file)) continue;
    const p = id === name ? plan : JSON.parse(fs.readFileSync(file, 'utf8'));
    index.push({ name: id, title: p.meta.name + ' [' + id + ']', tier: p.meta.tier, ...(p.study ? { study: true } : {}),
      sites: p.packages.filter(pkg => pkg.kind === 'site').length, stages: p.stages.length, center: p.center, gatesPass: p.summary.gatesPass });
  }
  index.sort((a, b) => Number(!!a.study) - Number(!!b.study));
  writeJSON(path.join(plans, 'index.json'), index);
  return { plan: path.join(entry, 'plan.json'), drawings: assets.size, plans: index.map(p => p.name) };
}

// region-plan.py supplies the same plan schema on stdin.
if (process.argv[1] === fileURLToPath(import.meta.url)) {
  publishPlan(process.argv[2], process.argv[3], JSON.parse(fs.readFileSync(0, 'utf8')), process.argv[4]);
}
