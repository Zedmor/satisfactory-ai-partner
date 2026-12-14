// Industrial planning pipeline (IPP): requirements → production MILP (HiGHS) → layout optimizer (Pareto candidates) →
// planner agent (spec) → layout model → CAD drawings → gates → reviewer agent → revise … → tiled game blueprints →
// final gates and review page. G5 (as-built vs model) runs later with: node asbuilt.mjs <save> report.json --layout ...
// Usage: node ipp.mjs --req requirements/hmf-2.json [--gen claude|codex] [--judge codex|claude] [--rounds 3] [--out runs/<name>] [--designer mk3]
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const arg = (k, d) => { const i = process.argv.indexOf('--' + k); return i > 0 ? process.argv[i + 1] : d; };
const HERE = path.dirname(fileURLToPath(import.meta.url));
const REQ_PATH = path.resolve(arg('req', path.join(HERE, 'requirements/hmf-2.json')));
const req = JSON.parse(fs.readFileSync(REQ_PATH, 'utf8'));
const GEN = arg('gen', 'claude'), JUDGE = arg('judge', 'codex'), ROUNDS = +arg('rounds', 3);
const DESIGNER = arg('designer', req.designer ?? 'mk3');
const RUN = path.resolve(arg('out', path.join(HERE, 'runs', `${req.project}-${GEN}-gen-${JUDGE}-judge`)));
const PY = path.join(HERE, '.venv/bin/python');
const GAMEDATA = process.env.SF_GAME_DATA || path.resolve(HERE, '../../references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json');
const CLAUDE = process.env.CLAUDE_BIN || 'claude', CODEX = process.env.CODEX_BIN || 'codex';   // on PATH by default
const read = (f) => fs.readFileSync(f, 'utf8');
const exists = (f) => fs.existsSync(f);
fs.mkdirSync(RUN, { recursive: true });
const log = (m) => { const l = `[${new Date().toISOString().slice(11, 19)}] ${m}`; console.log(l); fs.appendFileSync(path.join(RUN, 'log.txt'), l + '\n'); };

function run(cmd, args, opts = {}) {
  const r = spawnSync(cmd, args, { encoding: 'utf8', maxBuffer: 256 << 20, timeout: 30 * 60 * 1000, stdio: ['ignore', 'pipe', 'pipe'], cwd: HERE, ...opts });
  if (r.status !== 0 && !opts.allowFail) throw new Error(`${path.basename(cmd)} ${args.slice(0, 2).join(' ')} exit ${r.status}: ${(r.stderr || '').slice(-1500)} ${(r.stdout || '').slice(-500)}`);
  return r.stdout ?? '';
}
const lastJson = (out) => JSON.parse(out.trim().split('\n').filter(l => l.trim().startsWith('{')).pop());
const strip = (s) => JSON.parse(JSON.stringify(s, (k, v) => ['maxLength', 'maxItems', 'minItems', 'pattern', 'minimum', 'maximum'].includes(k) ? undefined : v));
function extractJson(text) {
  const t = text.trim().replace(/^```(?:json)?\s*/i, '').replace(/```\s*$/, '');
  return JSON.parse(t.slice(t.indexOf('{'), t.lastIndexOf('}') + 1));
}
function ask(agent, prompt, schema, { images = [], cwd, tag }) {
  fs.writeFileSync(path.join(cwd, `${tag}.prompt.txt`), prompt);
  if (agent === 'codex') {   // GPT-6.2 Astra (the Codex default model)
    const sf = path.join(cwd, `${tag}.schema.json`), of = path.join(cwd, `${tag}.out.json`);
    fs.writeFileSync(sf, JSON.stringify(strip(schema)));
    const args = ['exec', '-s', 'read-only', '--skip-git-repo-check', '--ephemeral', '-c', 'model_reasoning_effort="high"', '-C', cwd, '--output-schema', sf, '-o', of];
    if (images.length) args.push('-i', ...images);
    args.push('--', prompt);
    run(CODEX, args, { cwd });
    return extractJson(read(of));
  }
  // Claude Opus 5.5
  const args = ['-p', '--model', 'claude-opus-5-5', '--no-session-persistence', '--output-format', 'json', '--json-schema', JSON.stringify(schema)];
  if (images.length) args.push('--tools', 'Read', '--allowedTools', 'Read', '--add-dir', path.dirname(images[0])); else args.push('--tools', '');
  const p = images.length ? `${prompt}\n\nThe drawings are image files. Read every one with the Read tool before answering:\n${images.join('\n')}` : prompt;
  args.push('--', p);
  const out = JSON.parse(run(CLAUDE, args, { cwd }));
  fs.writeFileSync(path.join(cwd, `${tag}.raw.json`), JSON.stringify(out, null, 1));
  return out.structured_output ?? extractJson(out.result);
}

// ---------- 1. production MILP + layout optimizer ----------
const ALT = req.alternates ?? 'none', CELLS = (req.cells ?? [1, 2]).join(','), MODS = (req.moduleSizes ?? [0, 4]).join(','), ARCH = (req.archetypes ?? ['hall', 'modular']).join(',');
const planPath = path.join(RUN, 'plan.json');
const planMd = run(PY, ['-I', path.join(HERE, 'solve.py'), GAMEDATA, req.target, String(req.ratePerMin), planPath, '--alternates', ALT]);
fs.writeFileSync(path.join(RUN, 'plan.md'), planMd);
const plan = JSON.parse(read(planPath));
log(`plan (HiGHS, alternates ${ALT}): ${plan.totals.machines} machines, ${plan.totals.powerMW} MW, ${plan.steps.length} steps`);
const candPath = path.join(RUN, 'candidates.json');
const optOut = run(PY, ['-I', path.join(HERE, 'optimize.py'), '--solve', GAMEDATA, req.target, String(req.ratePerMin), candPath, '--alternates', ALT,
  '--cells', CELLS, '--modules', MODS, '--archetypes', ARCH, '--designer', DESIGNER, '--evals', String(req.optimizerEvals ?? 4000), '--floors', req.floors ?? '3-5']);
fs.writeFileSync(path.join(RUN, 'optimizer.txt'), optOut);
const cands = JSON.parse(read(candPath));
log(`optimizer: ${cands.evaluated} specs, Pareto ${cands.pareto}, ${cands.candidates.length} candidates`);
const variantPlan = (cells, m) => (cands.variants.find(v => v.cells === cells && v.moduleSize === m) ?? cands.variants[0]).plan;
const designBasis = read(path.join(HERE, 'design-basis.md'));
const allItems = [...new Set(cands.variants.flatMap(v => JSON.parse(read(v.plan)).steps.map(s => s.item)))];
const specSchema = JSON.parse(read(path.join(HERE, 'spec.schema.json')).replace('"__STEPS__"', allItems.map(s => JSON.stringify(s)).join(', ')));
Object.assign(specSchema.properties, { archetype: { type: 'string', enum: ARCH.split(',') }, moduleSize: { type: 'integer', enum: MODS.split(',').map(Number) },
  cells: { type: 'integer', enum: CELLS.split(',').map(Number) } });
specSchema.required.push('archetype', 'moduleSize', 'cells');
const reviewSchema = JSON.parse(read(path.join(HERE, 'review.schema.json')));
const stepTable = plan.steps.map(s => `- ${s.item}: level ${s.level}, ${s.machines}× ${s.machine} (${s.footprint[0]}×${s.footprint[1]} m, ${s.footprint[2]} m tall) @ ${(s.clock * 100).toFixed(0)}%, ${s.powerMW} MW; inputs ${s.inputs.map(i => `${i.item} ${i.perMin}/min`).join(', ')}`).join('\n');
const S = { mk1: 32, mk2: 40, mk3: 48 }[DESIGNER];

const GEN_PROMPT = (prev) => `You are the PLANT LAYOUT ENGINEER for a multi-floor Satisfactory factory. You don't draw geometry. You choose the
floor assignment and a few building parameters (a JSON spec), and a deterministic layout engine produces the full model, the CAD drawings and the blueprints.

## Requirements
${JSON.stringify(req, null, 1)}

## Design basis (rules the engine enforces and the reviewer checks)
${designBasis}

## MRP plan (${plan.totals.machines} machines, ${plan.totals.powerMW} MW)
${stepTable}
Raw: ${plan.raw.map(r => `${r.item} ${r.perMin}/min`).join(', ')}

## Production variants (HiGHS MILP; a k-cell variant = k identical cells, each making rate/k; module size n = steps rounded up to whole n-machine row modules)
${cands.variants.map(v => `- cells ${v.cells}, module ${v.moduleSize || 'none'}: ${v.machines} machines per cell`).join('\n')}
Per-variant step lists differ only in counts (and possibly recipes); assign every step of the variant you choose.

## Layout optimizer (searched ${cands.evaluated} specs with the engine; Pareto-optimal candidates, totals over all cells)
${cands.candidates.map(c => `#${c.rank} ${JSON.stringify({ metrics: { ...c.metrics, issues: undefined, powerPerFloor: undefined }, spec: { ...c.spec, rationale: undefined } })}`).join('\n')}
You may adopt a candidate, adapt it (e.g. better floor names, a better step order), or propose your own. Justify the trade-off against the requirements in the rationale.

## Engine geometry (use it to size the building)
- Building length = lengthBays × 8 m. From the west: core (coreBays × 8 m), then the header (about 2.5 m per material stream column, rounded up to 8 m; typically 24–32 m), then rows, then a 6 m east walkway.
- Machine pitch along a row = width + machineGapM, rounded up to 2 m. The engine moves a machine past each ${S} m tile cut, losing up to one pitch per cut.
- Row band depth = 2.5 + 2×(input lanes) + machine length + 2 + 2×(output lanes). Rows are separated by aisleM. Floor depth = 4 + bands + aisles + 4. The building width is the deepest floor rounded up to 8 m. Bands that would cross a ${S} m cut move to the next tile, which wastes depth.
- Belts crossing a tile cut each add a coupling. Long rows that span several tiles add couplings for every lane.
- Floor order: the floors array is bottom (L1) to top. Step order within a floor = row order from south to north.

${prev ? `## Previous round (${prev.round})
Your spec: ${JSON.stringify(prev.spec)}
Engine stats: ${JSON.stringify(prev.stats)}
Engine issues: ${JSON.stringify(prev.issues)}
Gates: ${JSON.stringify(prev.gatesBrief)}
Independent reviewer: ${JSON.stringify(prev.review)}
Revise the spec to fix the failed gates first, then address the reviewer's issues. Keep what works.` : '## Round 1: propose your best spec.'}

Return ONLY the spec JSON matching the schema.`;

const JUDGE_PROMPT = (spec, lay, gates) => `You are an independent INDUSTRIAL FACILITY DESIGN REVIEWER (plant layout and material flow) checking a multi-floor Satisfactory factory design.
You didn't design it. Be critical and specific, like a design review at a real engineering firm.

## Requirements
${JSON.stringify(req)}

## Design basis
${designBasis}

## Design under review
Spec (the designer's choices): ${JSON.stringify({ ...spec, rationale: undefined })}
Engine stats: ${JSON.stringify(lay.stats)}
Engine issues: ${JSON.stringify(lay.issues)}
Verification gates (computed, trustworthy): ${JSON.stringify(gates)}
Streams: ${JSON.stringify(lay.streams.map(s => ({ id: s.id, item: s.item, rate: s.rate, tier: s.tier, kind: s.kind, perFloor: s.perFloor })))}

The attached images are the drawing set: the process flow diagram (PFD), a general-arrangement (GA) plan for each floor (overhead belts dashed, tile cuts and coupling marks shown), the composite-blueprint key plan, and a 3D model (exploded and assembled).

Score each 0–10: flow (bottom-up progression, adjacency of consumers to their sources, header logic), capacity (tiers, lane budgets, headroom for rate increases), space (utilisation, compactness, sensible expansion space), access (walkability, maintenance access, egress, the stair), buildability (tile count, couplings to stitch, designer fit, in-game constructability), documentation (are the drawings clear, complete and correct?). Give an overall score, the top issues, and concrete changes the designer can make in spec terms (floor assignment and order, lengthBays, coreBays, aisleM, machineGapM).
Return ONLY JSON matching the schema.`;

// ---------- 2. rounds ----------
let prev = null; const history = [];
for (let r = 1; r <= ROUNDS; r++) {
  const dir = path.join(RUN, `round-${r}`); fs.mkdirSync(dir, { recursive: true });
  log(`round ${r}: planner ${GEN}`);
  const spec = ask(GEN, GEN_PROMPT(prev), specSchema, { cwd: dir, tag: 'planner' });
  spec.project = req.project; spec.rev = String.fromCharCode(64 + r); spec.designer = DESIGNER;
  fs.writeFileSync(path.join(dir, 'spec.json'), JSON.stringify(spec, null, 1));
  const layPath = path.join(dir, 'layout.json');
  const rPlan = variantPlan(spec.cells ?? 1, spec.moduleSize ?? 0);
  fs.copyFileSync(rPlan, path.join(dir, 'plan.json'));
  run(PY, ['-I', path.join(HERE, 'layout.py'), rPlan, path.join(dir, 'spec.json'), layPath, '--designer', DESIGNER]);
  const lay = JSON.parse(read(layPath));
  const cadDir = path.join(dir, 'cad');
  let cadSummary = null;
  if (exists(path.join(HERE, 'cad.py'))) {
    cadSummary = lastJson(run(PY, ['-I', path.join(HERE, 'cad.py'), layPath, cadDir], { allowFail: true }) || '{}');
    fs.writeFileSync(path.join(dir, 'cad-summary.json'), JSON.stringify(cadSummary, null, 1));
  }
  const gatesPath = path.join(cadDir, 'gates.json'); fs.mkdirSync(cadDir, { recursive: true });
  const gatesBrief = JSON.parse(run(PY, ['-I', path.join(HERE, 'verify.py'), rPlan, layPath, gatesPath, ...(cadSummary ? ['--cad', path.join(dir, 'cad-summary.json')] : [])]).trim().split('\n').pop());
  log(`round ${r}: ${lay.stats.building.lengthM}×${lay.stats.building.widthM}×${lay.stats.building.heightM} m, ${lay.stats.tiles.count} tiles, ${lay.stats.tiles.couplings.belt} couplings, gates ${JSON.stringify(gatesBrief)}`);
  if (process.argv.includes('--dry')) { log(`round ${r}: dry run, skipping reviewer`); history.push({ round: r, name: spec.name, dir, pass: Object.values(gatesBrief).every(g => g.pass), overall: 0 }); break; }
  const images = fs.existsSync(cadDir) ? fs.readdirSync(cadDir).filter(f => /^(pfd|ga-.*|keyplan|model-3d)\.png$/.test(f)).sort((a, b) => (a.startsWith('pfd') ? -1 : b.startsWith('pfd') ? 1 : a.localeCompare(b))).map(f => path.join(cadDir, f)) : [];
  log(`round ${r}: reviewer ${JUDGE} on ${images.length} drawings`);
  const review = ask(JUDGE, JUDGE_PROMPT(spec, lay, gatesBrief), reviewSchema, { images, cwd: dir, tag: 'review' });
  fs.writeFileSync(path.join(dir, 'review.json'), JSON.stringify(review, null, 1));
  if (exists(path.join(HERE, 'cad.py'))) run(PY, ['-I', path.join(HERE, 'cad.py'), layPath, cadDir, '--review', path.join(dir, 'review.json')], { allowFail: true });
  const pass = Object.values(gatesBrief).every(g => g.pass);
  log(`round ${r}: overall ${review.overall} ${JSON.stringify(review.scores)} gates ${pass ? 'PASS' : 'FAIL'}`);
  history.push({ round: r, name: spec.name, dir, pass, cells: spec.cells, moduleSize: spec.moduleSize, archetype: spec.archetype, modules: lay.stats.modules.distinct, overall: review.overall, ...review.scores, verdict: review.verdict, size: `${lay.stats.building.lengthM}×${lay.stats.building.widthM}×${lay.stats.building.heightM}`, tiles: lay.stats.tiles.count, couplings: lay.stats.tiles.couplings.belt, floors: lay.stats.building.floors });
  prev = { round: r, spec, stats: lay.stats, issues: lay.issues, gatesBrief, review };
  if (pass && review.overall >= 8.5) { log('gates pass and score >= 8.5, stopping'); break; }
}

if (process.argv.includes('--dry')) { log('dry run done'); process.exit(0); }
// ---------- 3. blueprints for the best passing round + gate G4 ----------
const best = [...history].sort((a, b) => (b.pass - a.pass) || (b.overall - a.overall) || (a.tiles * (a.cells ?? 1) - b.tiles * (b.cells ?? 1)) || (a.couplings - b.couplings))[0];   // ties: fewer placements, then fewer stitches
log(`best: round ${best.round} (${best.overall}, gates ${best.pass ? 'PASS' : 'FAIL'})`);
let bpNote = 'tile-bp.mjs not available';
if (exists(path.join(HERE, 'tile-bp.mjs'))) {
  const bpDir = path.join(best.dir, 'blueprints');
  const out = run('node', [path.join(HERE, 'tile-bp.mjs'), path.join(best.dir, 'layout.json'), bpDir], { allowFail: true });
  const sumPath = path.join(bpDir, 'tile-bp-summary.json');
  if (!exists(sumPath) && out.trim()) fs.writeFileSync(sumPath, out.trim().split('\n').pop());
  const g = JSON.parse(run(PY, ['-I', path.join(HERE, 'verify.py'), path.join(best.dir, 'plan.json'), path.join(best.dir, 'layout.json'), path.join(best.dir, 'cad', 'gates.json'),
    '--cad', path.join(best.dir, 'cad-summary.json'), '--bp', sumPath]).trim().split('\n').pop());
  bpNote = JSON.stringify(g);
  run(PY, ['-I', path.join(HERE, 'cad.py'), path.join(best.dir, 'layout.json'), path.join(best.dir, 'cad'), '--review', path.join(best.dir, 'review.json')], { allowFail: true });
  log(`blueprints: ${bpNote}`);
}
const md = [`# IPP run: ${req.project}: ${req.target} ${req.ratePerMin}/min (planner ${GEN}, reviewer ${JUDGE}, designer ${DESIGNER})`, '',
  '| round | design | cells | module | arch | floors | cell size m | tiles/cell | couplings/cell | modules | gates | flow | cap | space | access | build | docs | overall |', '|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|',
  ...history.map(h => `| ${h.round} | ${h.name} | ${h.cells} | ${h.moduleSize || '-'} | ${h.archetype} | ${h.floors} | ${h.size} | ${h.tiles} | ${h.couplings} | ${h.modules} | ${h.pass ? 'PASS' : 'FAIL'} | ${h.flow} | ${h.capacity} | ${h.space} | ${h.access} | ${h.buildability} | ${h.documentation} | **${h.overall}** |`),
  '', ...history.map(h => `**Round ${h.round}:** ${h.verdict}`), '', `Best: round ${best.round}. Final gates: ${bpNote}`].join('\n');
fs.writeFileSync(path.join(RUN, 'summary.md'), md);
log('done → ' + path.join(RUN, 'summary.md'));
