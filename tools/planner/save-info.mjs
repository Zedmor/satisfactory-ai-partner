// Save report: what a Satisfactory .sav holds, for planning (read-only; the save is untrusted data, it is only parsed).
// Usage: node save-info.mjs <file.sav> [more.sav ...] [--headers] [--json out.json] [--md out.md] [--unlocks unlocks.json]
//                           [--dump <class> [--limit 3] [--chars 6000]]
//   several saves: headers of all, newest first (by the save time inside the file); the newest is analysed
//   --headers  only the headers
//   --json/--md  write the analysis: unlocks, game phase, power, machines, item balance (production chains),
//                inventory (storage and machine buffers), factories (machines joined by belts and pipes)
//   --unlocks  write the unlock basis for the planners (techlevel.py --unlocks, base.py "unlocks": "save"):
//              {basis: 'save', session, tier, schematics, mam, mamClasses, alternateRecipes, notBought}. No file path.
//   --dump     print the raw properties of objects whose class contains <class> (to work out what to extract)
// Building ids: every machine, storage, station, splitter, pump and vehicle gets a short id, "CPG9", that stays the same in
// later saves (registry tools/planner/runs/tags/<session>.json; see tagBuildings in savelib). The 3D viewer finds them.
// Analysis code: savelib.mjs (shared with the 3D viewer, tools/viewer).
import fs from 'node:fs';
import path from 'node:path';
import { parseSave, loadGameData, analyze, tagBuildings, tagFile, saveTime, hms, cls, posM, Parser } from './savelib.mjs';

const argv = process.argv.slice(2);
const opt = (k) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : null; };
const VALUED = new Set(['--json', '--md', '--unlocks', '--dump', '--limit', '--chars']);
const files = argv.filter((a, i) => a.endsWith('.sav') && !VALUED.has(argv[i - 1]));
if (!files.length) { console.error('usage: node save-info.mjs <file.sav> [...] [--headers] [--json out.json] [--md out.md]'); process.exit(2); }

const rows = [];
for (const f of files) {
  try { const ctx = parseSave(f); rows.push({ f, ctx, saved: saveTime(ctx.header.saveDateTime) }); }
  catch (e) { rows.push({ f, error: String(e).slice(0, 160) }); }
}
rows.sort((a, b) => String(b.saved || '').localeCompare(String(a.saved || '')));
for (const r of rows) {
  if (r.error) { console.log(`${path.basename(r.f)}: cannot parse (${r.error})`); continue; }
  const h = r.ctx.header;
  console.log(`${r.saved}  ${hms(h.playDurationSeconds).padStart(8)}  session "${h.sessionName}"  ${path.basename(r.f)}  ` +
    `(save v${h.saveVersion}, build ${h.buildVersion}${h.creativeModeEnabled ? ', Advanced Game Settings on' : ''}${h.isModdedSave ? ', modded' : ''})`);
}
if (argv.includes('--headers')) process.exit(0);
const top = rows.find((r) => !r.error);
if (!top) process.exit(1);

if (opt('--dump')) {
  const m = top.ctx.objs.filter((o) => cls(o).includes(opt('--dump'))).slice(0, Number(opt('--limit') || 3));
  console.log(Parser.JSONStringifyModified(m.map((o) => ({ class: cls(o), instance: o.instanceName, transform: o.transform, properties: o.properties })), 1)
    .slice(0, Number(opt('--chars') || 6000)));
  process.exit(0);
}

const f1 = (v) => (Math.abs(v) >= 100 ? Math.round(v) : Math.round(v * 10) / 10).toLocaleString('en-US');
const pct = (v) => `${Math.round(v * 100)}%`;
const tags = tagBuildings(top.ctx);
const a = analyze(top.ctx, loadGameData(), { tags });
const T = (x) => (x.tag ? `${x.tag} ` : '');
const slow = a.machines.filter((m) => m.state !== 'running').sort((x, y) => x.util - y.util);
const short = a.fluidNetworks.filter((n) => n.short > 0);
const tagged = top.ctx.objs.filter((o) => tags.has(o.instanceName)).map((o) => {
  const m = a.machines.find((x) => x.id === o.instanceName), c = a.inventory.containers.find((x) => x.id === o.instanceName);
  return { tag: tags.get(o.instanceName), name: m?.name || c?.name || cls(o).replace(/^(Build|BP)_|_C$/g, ''), what: m ? `${m.recipe} ${pct(m.util)}` : '', pos: posM(o) };
}).sort((x, y) => x.tag.localeCompare(y.tag, 'en', { numeric: true }));
const { header: h, unlocks: u, where: w, power: p } = a;
const byRecipe = {};
for (const m of a.machines) { const k = `${m.name} | ${m.recipe}`; (byRecipe[k] ||= []).push(m); }
const md = [
  `# Save "${h.file}": session "${h.session}"`, '',
  `Saved ${h.saved}, played ${h.play}, save v${h.saveVersion}, build ${h.build} (game data build ${h.gameDataBuild})${h.advancedGameSettings ? ', Advanced Game Settings on' : ''}.`, '',
  `Mods: ${h.mods.join(', ') || (h.modded ? 'yes (list not stored)' : 'none')}.`, '',
  `**Tier ${u.tier}** (highest milestone bought), Blueprint Designer ${u.designer}. Space Elevator: game ${u.spaceElevator.current} (phases delivered so far), next delivery ${u.spaceElevator.target}.`, '',
  `HUB at ${JSON.stringify(w.hubM)} m, player at ${JSON.stringify(w.playerM)} m (world metres, y south). Buildings span x ${w.extentM.x?.join('..')}, y ${w.extentM.y?.join('..')}, z ${w.extentM.z?.join('..')} m.`, '',
  `Visited: ${w.visitedAreas.join(', ')}.`, '',
  `Power: ${p.nowMW} MW generated now of ${p.maxMW} MW installed (${Object.entries(p.generators).map(([k, v]) => `${v} x ${k}`).join(', ')}).`, '',
  '## Milestones', '', ...Object.keys(u.milestonesByTier).sort((x, y) => x - y).map((t) => `- T${t}: ${u.milestonesByTier[t].join(', ')}`), '',
  'Not bought yet: ' + (Object.keys(u.notBought).sort((x, y) => x - y).map((t) => `T${t} ${u.notBought[t].join(', ')}`).join('; ') || '-'), '',
  `## MAM research (${u.mam.length}; trees: ${u.researchTrees.join(', ') || '-'})`, '', u.mam.join(', ') || '-', '',
  `## Alternate recipes (${u.alternates.length})`, '', u.alternates.join(', ') || '-', '',
  '## Item balance (production chains)', '',
  '"Max" = all machines at their clock with full input; "now" = scaled by each machine\'s productivity over its last ~5 min.', '',
  '| Item | Made now /min | Made max | Used now /min | Used max | Net now | Makers | Users |', '|---|---|---|---|---|---|---|---|',
  ...a.balance.map((x) => `| ${x.item}${x.unit === 'm3' ? ' (m³)' : ''} | ${f1(x.madeNow)} | ${f1(x.madeMax)} | ${f1(x.usedNow)} | ${f1(x.usedMax)} | ${x.netNow > 0 ? '+' : ''}${f1(x.netNow)} | ${x.makers} | ${x.users} |`), '',
  `## Factories (${a.factories.length}, machines joined by belts and pipes)`, '',
  '| Id | Makes (net /min now) | Needs from outside (/min) | Machines | Avg productivity | Centre m |', '|---|---|---|---|---|---|',
  ...a.factories.map((f) => `| ${f.id} | ${f.products.map(([i, r]) => `${i} ${f1(r)}`).join(', ') || '-'} | ${f.inputs.map(([i, r]) => `${i} ${f1(r)}`).join(', ') || '-'} | ${f.machines.length} | ${f.util}% | ${f.center.slice(0, 2).join(', ')} |`), '',
  `## Below full speed (${slow.length} of ${a.machines.length} machines)`, '',
  'Why, from the machine\'s own buffers: "output full" = nothing takes its output (belt backed up), "starved" = an input buffer is empty.', '',
  '| Id | Machine | Recipe | Productivity | Why |', '|---|---|---|---|---|',
  ...slow.map((m) => `| ${m.tag || '-'} | ${m.name} | ${m.recipe} | ${pct(m.util)} | ${m.state} |`), '',
  `## Pipe networks short of supply (${short.length} of ${a.fluidNetworks.length})`, '',
  'Supply and demand are full rates of the extractors and machines on the network, m³/min.', '',
  '| Pipe | Supply | Demand | Short | Machines |', '|---|---|---|---|---|',
  ...short.map((n) => `| ${n.id} | ${f1(n.supply)} | ${f1(n.demand)} | ${f1(n.short)} | ${n.machines.join('; ')} |`), '',
  '## Machines by recipe', '', '| Machine | Recipe | Count | Productivity now |', '|---|---|---|---|',
  ...Object.entries(byRecipe).sort((x, y) => y[1].length - x[1].length).map(([k, ms]) => `| ${k.split(' | ')[0]} | ${k.split(' | ')[1]} | ${ms.length} | ${pct(ms.reduce((s, m) => s + m.util, 0) / ms.length)} |`), '',
  `## Inventory: storage (${a.inventory.containers.length} places) and machine buffers`, '',
  '| Item | In storage | Places | In machine buffers |', '|---|---|---|---|',
  ...a.inventory.totals.map((t) => `| ${t.item} | ${f1(t.stored)} | ${t.places} | ${f1(t.inMachines)} |`), '',
  '### Storage contents', '',
  ...a.inventory.containers.filter((c) => Object.keys(c.items).length).map((c) => `- ${T(c)}${c.name} at ${c.pos.slice(0, 2).join(', ')}: ${Object.entries(c.items).map(([k, v]) => `${f1(v)} ${k}`).join(', ')}`), '',
  `Empty: ${a.inventory.containers.filter((c) => !Object.keys(c.items).length).length} storage places.`, '',
];
if (tags.size) md.push(`## Building ids (${tagged.length})`, '',
  `Type and number, the same in later saves (registry ${path.relative(process.cwd(), tagFile(top.ctx))}). Search them in the 3D viewer.`, '',
  '| Id | Building | Recipe, productivity | At m (x, y, z) |', '|---|---|---|---|',
  ...tagged.map((t) => `| ${t.tag} | ${t.name} | ${t.what} | ${t.pos.map(Math.round).join(', ')} |`), '');
if (opt('--json')) fs.writeFileSync(path.resolve(opt('--json')), JSON.stringify(a, null, 1));
if (opt('--md')) fs.writeFileSync(path.resolve(opt('--md')), md.join('\n'));
if (opt('--unlocks')) {   // the planners' unlock basis: what is bought, never where the save lives
  const ub = { basis: 'save', session: h.session, saved: h.saved, tier: u.tier, designer: u.designer, schematics: u.schematics, mam: u.mam, mamClasses: u.mamClasses,
    alternateRecipes: u.alternateRecipes, notBought: u.notBought, unknownSchematics: u.unknownSchematics };
  fs.writeFileSync(path.resolve(opt('--unlocks')), JSON.stringify(ub, null, 1));
}
console.log('\n' + md.slice(0, 13).join('\n'));
