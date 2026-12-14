// Site design loop (docs/22): a designer agent with tools places and turns a hub module and its connections; a reviewer
// agent checks the choice; the designer revises. The planner does all the geometry and the gates; the agents only choose
// knobs (design.mjs) and judge the results (reports and site maps). Nothing in the repo changes: the result is a proposal
// with the command that writes it into the base.json.
// Usage: node designloop.mjs --base requirements/l1-logistics.json --save <file.sav> --viewer ../viewer/runs/<name>
//          [--session hub-a] [--rounds 2] [--judge codex|claude] [--budget 4] (USD per designer round)
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const argv = process.argv.slice(2);
const opt = (k, d = null) => { const i = argv.indexOf('--' + k); return i >= 0 ? argv[i + 1] : d; };
const BASE = opt('base'), SAVE = opt('save'), VIEWER = opt('viewer');
if (!BASE || !VIEWER) { console.error('usage: node designloop.mjs --base <base.json> --viewer <viewer-run> [--save <file.sav>] [--session s] [--rounds 2] [--judge codex|claude]'); process.exit(2); }
const SESSION = opt('session', `hub-${new Date().toISOString().slice(0, 16).replace(/[-:T]/g, '')}`), ROUNDS = +opt('rounds', 2), JUDGE = opt('judge', 'codex');
const BUDGET = opt('budget', '4');
const CLAUDE = process.env.CLAUDE_BIN || 'claude', CODEX = process.env.CODEX_BIN || 'codex';
const SDIR = path.join(HERE, 'runs', 'design', SESSION);
const read = (f) => fs.readFileSync(f, 'utf8');
const log = (m) => { const l = `[${new Date().toISOString().slice(11, 19)}] ${m}`; console.log(l); fs.appendFileSync(path.join(SDIR, 'loop-log.txt'), l + '\n'); };
const sh = (cmd, args, o = {}) => {
  const r = spawnSync(cmd, args, { encoding: 'utf8', cwd: HERE, maxBuffer: 256 << 20, timeout: 60 * 60 * 1000, stdio: ['ignore', 'pipe', 'pipe'], ...o });
  if (r.status !== 0 && !o.allowFail) throw new Error(`${path.basename(cmd)} exit ${r.status}: ${(r.stderr || '').slice(-1500)} ${(r.stdout || '').slice(-800)}`);
  return r.stdout || '';
};
const design = (...a) => JSON.parse(sh('node', [path.join(HERE, 'design.mjs'), a[0], SESSION, ...a.slice(1)]));
const extractJson = (t) => { const s = t.trim().replace(/^```(?:json)?\s*/i, '').replace(/```\s*$/, ''); return JSON.parse(s.slice(s.indexOf('{'), s.lastIndexOf('}') + 1)); };
const strip = (s) => JSON.parse(JSON.stringify(s, (k, v) => (['maxLength', 'maxItems', 'minItems', 'pattern', 'minimum', 'maximum'].includes(k) ? undefined : v)));

// ---------- the session and the starting plan ----------
fs.mkdirSync(SDIR, { recursive: true });
design('init', '--base', BASE, '--viewer', VIEWER, ...(SAVE ? ['--save', SAVE] : []));
const v1 = fs.existsSync(path.join(SDIR, 'v01', 'report.json')) ? JSON.parse(read(path.join(SDIR, 'v01', 'report.json'))) : design('try', JSON.stringify({ note: 'the starting plan, unchanged' }));
log(`session ${SESSION}: start v01 pass ${v1.pass}, rough cost ${v1.roughCost}, crossings ${v1.totals?.crossings}`);
const mcp = path.join(SDIR, 'mcp.json');
fs.writeFileSync(mcp, JSON.stringify({ mcpServers: { design: { command: 'node', args: [path.join(HERE, 'design-mcp.mjs'), SESSION] } } }));
const principles = read(path.join(HERE, '../../docs/13-principles.md'));
const d18 = read(path.join(HERE, '../../docs/18-logistics.md'));
const hm1 = d18.slice(d18.indexOf('## The hub module HM-1'), d18.indexOf('## Picking and dispatch'));

const CHOICE = { type: 'object', additionalProperties: false, required: ['choice', 'rationale', 'tradeoffs', 'issues', 'missingKnobs', 'alternatives'],
  properties: { choice: { type: 'string', description: 'the variant id you recommend, e.g. v07' }, rationale: { type: 'string' },
    tradeoffs: { type: 'array', items: { type: 'string' } }, issues: { type: 'array', items: { type: 'string' }, description: 'what is still wrong with the choice and how to build around it' },
    missingKnobs: { type: 'array', items: { type: 'object', additionalProperties: false, required: ['knob', 'why'], properties: { knob: { type: 'string' }, why: { type: 'string' } } },
      description: 'changes you wanted but no knob allows (they become planner changes)' },
    alternatives: { type: 'array', items: { type: 'string' }, description: 'runner-up variant ids' } } };
const REVIEW = { type: 'object', additionalProperties: false, required: ['scores', 'overall', 'issues', 'verdict'],
  properties: { scores: { type: 'object', additionalProperties: false, required: ['organisation', 'buildability', 'growth', 'principles'],
    properties: { organisation: { type: 'number' }, buildability: { type: 'number' }, growth: { type: 'number' }, principles: { type: 'number' } } },
    overall: { type: 'number' }, issues: { type: 'array', items: { type: 'object', additionalProperties: false, required: ['severity', 'what', 'fix'],
      properties: { severity: { type: 'string', enum: ['high', 'medium', 'low'] }, what: { type: 'string' }, fix: { type: 'string' } } } }, verdict: { type: 'string' } } };

const DESIGNER = (prev) => `You are the SITE DESIGNER for a hub module (a multi-storey warehouse) in the game Satisfactory. You do not draw
geometry. You choose a few knobs; a deterministic planner places the module, routes its belts, truck road and rail spur on the
save's terrain, checks the gates and reports. Your tools (MCP server "design"): knobs, try_variant, find_sites, list_variants,
show_variant, view_3d. Each try takes about 10 s and returns the report and a site map (north up; red x = a crossing).

## Goal
Place and orient the module and its connections so that they are buildable and well organised:
1. Gates pass (G0 master plan, G0 site plan, G2); every belt and road routed (none "unrouted").
2. The connections do not tangle: no road through the module's own belts or spur next to the building, few crossings,
   above all no road or belt over a rail line (bridges). Inbound belts short and direct from their plants; the road
   leaves towards its customers; the spur short, grade at most 10 %, curves of at least 20 m radius (trains need about 20 m).
3. Little fill under the pad and little structure more than 8 m above the ground.
4. Room to grow: the reserved platforms and truck stations, and a free side to extend.
5. The principles below (docs/13): rail first, trucks only for the last mile, docks with buffers, reserved corridors.
Use about 12 tries in this round. Explore first (yaw 0/90/180/270; find_sites for other plots; the collector heads; the yards'
service), then refine the best. Use view_3d once or twice on the finalists. A change of yaw needs a plot that fits the
turned pad: check it with find_sites. Prefer a clearly better layout over a small gain in the rough cost; the rough cost
is only a hint.

## Principles (docs/13)
${principles}

## The hub module HM-1 (docs/18)
${hm1}

## The starting plan (v01)
${JSON.stringify(v1)}
${prev ? `
## The reviewer's verdict on your last choice (${prev.choice})
${JSON.stringify(prev.review)}
Address the high and medium issues where a knob allows; say which need a planner change (missingKnobs). The variants you
tried so far are in list_variants.` : ''}

Finish with ONLY the JSON (schema given): the variant you recommend, why, the trade-offs, what is still wrong, the knobs you
missed, and the runner-ups.`;

const REVIEWER = (choice, rep, start) => `You are an independent reviewer of a site plan for a hub module (a multi-storey warehouse) in Satisfactory,
like a design review at an engineering firm. You did not design it. Be specific and critical.
Rules (docs/13):
${principles}

The designer recommends ${choice.choice}: ${JSON.stringify(choice)}
Its planner report (computed, trustworthy): ${JSON.stringify(rep)}
The starting plan's report for comparison: ${JSON.stringify(start)}
The images: the chosen variant's site map, then the starting plan's (north up; module grey, pad dotted, site works green, rails
red, belts magenta, roads navy, the save's buildings as dots, red x = a crossing).
Score 0-10: organisation (do the connections tangle, are they direct), buildability (crossings, bridges, grades, curves,
fill, height above the ground), growth (room for the reserved docks and a bigger module), principles (docs/13). overall 0-10.
List the issues with a fix each. Return ONLY JSON matching the schema.`;

function askClaude(prompt, schema, tag, { tools = false, images = [] } = {}) {
  fs.writeFileSync(path.join(SDIR, `${tag}.prompt.txt`), prompt);
  const args = ['-p', '--model', 'claude-opus-5-5', '--no-session-persistence', '--output-format', 'json', '--json-schema', JSON.stringify(schema),
    '--strict-mcp-config', '--permission-mode', 'dontAsk'];
  if (tools) args.push('--tools', '', '--mcp-config', mcp, '--allowedTools', 'mcp__design', '--max-budget-usd', BUDGET);
  else if (images.length) args.push('--tools', 'Read', '--allowedTools', 'Read', '--add-dir', SDIR);
  else args.push('--tools', '');
  const p = images.length ? `${prompt}\n\nThe images are files. Read every one with the Read tool before answering:\n${images.join('\n')}` : prompt;
  args.push('--', p);
  const out = JSON.parse(sh(CLAUDE, args, { cwd: SDIR }));
  fs.writeFileSync(path.join(SDIR, `${tag}.raw.json`), JSON.stringify(out, null, 1));
  return out.structured_output ?? extractJson(out.result);
}
function askCodex(prompt, schema, tag, images) {
  fs.writeFileSync(path.join(SDIR, `${tag}.prompt.txt`), prompt);
  const sf = path.join(SDIR, `${tag}.schema.json`), of = path.join(SDIR, `${tag}.out.json`);
  fs.writeFileSync(sf, JSON.stringify(strip(schema)));
  const args = ['exec', '-s', 'read-only', '--skip-git-repo-check', '--ephemeral', '-c', 'model_reasoning_effort="high"', '-C', SDIR, '--output-schema', sf, '-o', of];
  if (images.length) args.push('-i', ...images);
  args.push('--', prompt);
  sh(CODEX, args, { cwd: SDIR });
  return extractJson(read(of));
}
const reportOf = (vid) => { const f = path.join(SDIR, vid, 'report.json'); return fs.existsSync(f) ? JSON.parse(read(f)) : null; };

// ---------- rounds ----------
const history = [];
let prev = null;
for (let r = 1; r <= ROUNDS; r++) {
  log(`round ${r}: designer (claude, tools: design)`);
  const choice = askClaude(DESIGNER(prev), CHOICE, `designer-${r}`, { tools: true });
  const rep = reportOf(choice.choice);
  if (!rep) { log(`round ${r}: the designer chose ${choice.choice}, which did not run; stopping`); history.push({ round: r, choice }); break; }
  log(`round ${r}: chose ${choice.choice} (pass ${rep.pass}, rough cost ${rep.roughCost}, crossings ${rep.totals.crossings}, road over rail ${rep.totals.roadOrBeltOverRail})`);
  const images = [rep.map, v1.map].filter((f) => f && fs.existsSync(f));
  log(`round ${r}: reviewer ${JUDGE}`);
  const review = JUDGE === 'codex' ? askCodex(REVIEWER(choice, rep, v1), REVIEW, `review-${r}`, images) : askClaude(REVIEWER(choice, rep, v1), REVIEW, `review-${r}`, { images });
  log(`round ${r}: overall ${review.overall} ${JSON.stringify(review.scores)}`);
  history.push({ round: r, choice, review, report: { pass: rep.pass, roughCost: rep.roughCost, totals: rep.totals, variant: rep.variant } });
  prev = { choice: choice.choice, review };
  if (rep.pass && review.overall >= 8.5) { log('gates pass and the review scores 8.5 or more: stopping'); break; }
}

// ---------- the proposal ----------
const best = [...history].filter((h) => h.review).sort((a, b) => (b.report.pass - a.report.pass) || (b.review.overall - a.review.overall))[0];
const all = design('list');
const md = [`# Site design: ${path.basename(BASE)} (session ${SESSION}; designer Claude with the design tools, reviewer ${JUDGE})`, '',
  '| variant | gates | rough cost | belts m | road m | spur m | crossings | road or belt over rail | > 8 m above ground (m) | fill m | knobs |', '|---|---|---|---|---|---|---|---|---|---|---|',
  ...all.map((v) => `| ${v.id} | ${v.pass ? 'pass' : 'FAIL'} | ${v.roughCost} | ${v.totals?.beltM} | ${v.totals?.roadM} | ${v.totals?.spurM} | ${v.totals?.crossings} | ${v.totals?.roadOrBeltOverRail} | ${v.totals?.aboveGround8mM} | ${v.fillM} | ${JSON.stringify({ ...v.variant, note: undefined }).replace(/\|/g, '/')} |`),
  '', ...history.flatMap((h) => [`## Round ${h.round}: ${h.choice.choice}`, '', h.choice.rationale, '', ...(h.choice.tradeoffs || []).map((t) => `- trade-off: ${t}`),
    ...(h.choice.issues || []).map((t) => `- still wrong: ${t}`), ...(h.choice.missingKnobs || []).map((k) => `- missing knob: ${k.knob}: ${k.why}`), '',
    ...(h.review ? [`Review: overall ${h.review.overall}/10 ${JSON.stringify(h.review.scores)}. ${h.review.verdict}`, '', ...h.review.issues.map((i) => `- ${i.severity}: ${i.what} Fix: ${i.fix}`), ''] : [])]),
  best ? `**Proposal: ${best.choice.choice}** (round ${best.round}, review ${best.review.overall}/10). Map: ${path.relative(HERE, reportOf(best.choice.choice).map || '')}.` : 'No proposal.',
  best ? `To adopt it: \`node design.mjs apply ${SESSION} ${best.choice.choice} --to ${path.relative(HERE, path.resolve(BASE))}\`, then rerun base.py and regress.sh.` : '',
  '', 'Checked offline only, on the approximate terrain. Nothing is calibrated in the game.'].join('\n');
fs.writeFileSync(path.join(SDIR, 'summary.md'), md);
log(`done: ${path.join(SDIR, 'summary.md')}`);
