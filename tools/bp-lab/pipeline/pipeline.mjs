// Generator → build → render → judge loop for blueprint shells.
// Usage: node pipeline.mjs --gen claude|codex --judge claude|codex --rounds 3 --out <runDir>
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const arg = (k, d) => { const i = process.argv.indexOf('--' + k); return i > 0 ? process.argv[i + 1] : d; };
const GEN = arg('gen', 'claude'), JUDGE = arg('judge', 'codex'), ROUNDS = +arg('rounds', 3);
const HERE = path.dirname(fileURLToPath(import.meta.url)), LAB = path.dirname(HERE);
const RUN = path.resolve(arg('out', path.join(HERE, `run-${GEN}-gen-${JUDGE}-judge`)));
const DOWNLOADS = process.env.SF_DOWNLOADS || path.resolve(LAB, '../../downloads');
const CORE = path.join(DOWNLOADS, 'scim-10327'), TPL = path.join(DOWNLOADS, 'scim-4047');
const CLAUDE = process.env.CLAUDE_BIN || 'claude', CODEX = process.env.CODEX_BIN || 'codex';   // on PATH by default
const read = (f) => fs.readFileSync(f, 'utf8');
const catalog = read(path.join(HERE, 'catalog.md')), reqs = read(path.join(HERE, 'requirements.json'));
const kitSchema = JSON.parse(read(path.join(HERE, 'kit.schema.json'))), judgeSchema = JSON.parse(read(path.join(HERE, 'judge.schema.json')));
fs.mkdirSync(RUN, { recursive: true });
const log = (m) => { const l = `[${new Date().toISOString().slice(11, 19)}] ${m}`; console.log(l); fs.appendFileSync(path.join(RUN, 'log.txt'), l + '\n'); };

// OpenAI strict structured outputs reject some JSON Schema keywords, so strip them for Codex. The prompt still states the limits.
const strip = (s) => JSON.parse(JSON.stringify(s, (k, v) => ['maxLength', 'maxItems', 'minItems', 'pattern'].includes(k) ? undefined : v));
function extractJson(text) {
  const t = text.trim().replace(/^```(?:json)?\s*/i, '').replace(/```\s*$/, '');
  const a = t.indexOf('{'), b = t.lastIndexOf('}');
  return JSON.parse(t.slice(a, b + 1));
}
function run(cmd, args, opts = {}) {
  const r = spawnSync(cmd, args, { encoding: 'utf8', maxBuffer: 64 << 20, timeout: 20 * 60 * 1000, stdio: ['ignore', 'pipe', 'pipe'], ...opts });
  if (r.status !== 0) throw new Error(`${path.basename(cmd)} exit ${r.status}: ${(r.stderr || '').slice(-800)} ${(r.stdout || '').slice(-400)}`);
  return r.stdout;
}
function ask(agent, prompt, schema, { image, cwd, tag }) {
  fs.writeFileSync(path.join(cwd, `${tag}.prompt.txt`), prompt);
  if (agent === 'codex') {
    const sf = path.join(cwd, `${tag}.schema.json`), of = path.join(cwd, `${tag}.out.json`);
    fs.writeFileSync(sf, JSON.stringify(strip(schema)));
    const args = ['exec', '-s', 'read-only', '--skip-git-repo-check', '--ephemeral', '-c', 'model_reasoning_effort="high"', '-C', cwd, '--output-schema', sf, '-o', of];
    if (image) args.push('-i', image);
    args.push('--', prompt);
    run(CODEX, args, { cwd });
    return extractJson(read(of));
  }
  // claude (Opus 5.5)
  const args = ['-p', '--model', 'claude-opus-5-5', '--no-session-persistence', '--output-format', 'json', '--json-schema', JSON.stringify(schema)];
  if (image) args.push('--tools', 'Read', '--allowedTools', 'Read', '--add-dir', path.dirname(image)); else args.push('--tools', '');
  args.push('--', image ? `${prompt}\n\nThe rendered preview image is at: ${image} . Read it with the Read tool before judging.` : prompt);
  const out = JSON.parse(run(CLAUDE, args, { cwd }));
  fs.writeFileSync(path.join(cwd, `${tag}.raw.json`), JSON.stringify(out, null, 1));
  return out.structured_output ?? extractJson(out.result);
}

const GEN_PROMPT = (prev) => `You are the DESIGNER of a decorative building shell for a Satisfactory factory module.
You don't place geometry. You fill in a style-kit JSON, and deterministic code turns it into a blueprint.

## Requirements (from the player)
${reqs}

## What you can choose (the catalog)
${catalog}

Limits: title and subtitle at most 24 characters each, port tag text and label at most 16 characters each, at most 3 port tags, each tier pattern 1–4 pieces, hex colours like #FF8C00.
${prev ? `## Previous round (round ${prev.round})
Your kit:
${JSON.stringify(prev.kit, null, 1)}
An independent judge reviewed a render of it:
${JSON.stringify(prev.judge, null, 1)}
Improve the design to address the judge's issues while keeping what works. Don't regress on the "must" requirements.` : '## Round 1: propose your best design.'}

Return ONLY the kit JSON matching the schema.`;

const JUDGE_PROMPT = (kit, stats) => `You are an independent ARCHITECTURAL REVIEWER for Satisfactory factory blueprints. Be critical and specific. You didn't design this.

## The player's requirements
${reqs}

## The vocabulary the designer can use (so your suggested changes are actionable)
${catalog}

## The generated design
Kit (what was built): ${JSON.stringify({ ...kit, rationale: undefined })}
Build stats: ${JSON.stringify(stats)}
The attached image is a rough 3D preview: isometric front-right, front elevation (the belt and road side, with sign text drawn as labels), and isometric back-left. Translucent blue panels are glazing, the brown boxes inside are the foundries, the yellow posts are painted beams, and the top is the roof frame. The renderer is crude: judge the design intent, not the render quality.

Score each 0–10: requirements (all "must" items met?), composition (rhythm, proportion, hierarchy), colour (harmony, accent use), signage (readable, informative, placed well, doesn't cover ports), practicality (belt access, material restraint). Give overall 0–10, the main issues, and concrete changes in catalog terms.
Return ONLY JSON matching the schema.`;

let prev = null; const history = [];
for (let r = 1; r <= ROUNDS; r++) {
  const dir = path.join(RUN, `round-${r}`); fs.mkdirSync(dir, { recursive: true });
  log(`round ${r}: generating with ${GEN}`);
  let kit = ask(GEN, GEN_PROMPT(prev), kitSchema, { cwd: dir, tag: 'gen' });
  fs.writeFileSync(path.join(dir, 'kit.json'), JSON.stringify(kit, null, 1));
  const bpDir = path.join(dir, `AIP-Foundry-${GEN}-r${r}`);
  const stats = JSON.parse(run('node', [path.join(LAB, 'shell.mjs'), CORE, TPL, bpDir, path.join(dir, 'kit.json')], { cwd: LAB }).trim().split('\n').pop());
  run('node', [path.join(LAB, 'inspect.mjs'), bpDir, '--dump', path.join(dir, 'bp.json')], { cwd: LAB });
  const png = path.join(dir, 'render.png');
  run('python3', ['-I', path.join(LAB, 'render.py'), path.join(dir, 'bp.json'), png, `${GEN} round ${r}: ${kit.name}`], { cwd: LAB });
  fs.rmSync(path.join(dir, 'bp.json'));
  log(`round ${r}: built ${stats.addedPieces} pieces, judging with ${JUDGE}`);
  const judge = ask(JUDGE, JUDGE_PROMPT(kit, stats), judgeSchema, { image: png, cwd: dir, tag: 'judge' });
  fs.writeFileSync(path.join(dir, 'judge.json'), JSON.stringify(judge, null, 1));
  log(`round ${r}: overall ${judge.overall} ${JSON.stringify(judge.scores)}`);
  history.push({ round: r, name: kit.name, pieces: stats.addedPieces, ...judge.scores, overall: judge.overall, verdict: judge.verdict });
  prev = { round: r, kit, judge };
  if (judge.overall >= 9) { log('score >= 9, stopping early'); break; }
}
const md = [`# Run: generator=${GEN}, judge=${JUDGE}`, '', '| round | design | pieces | req | comp | colour | signage | pract | overall |', '|---|---|---|---|---|---|---|---|---|',
  ...history.map(h => `| ${h.round} | ${h.name} | ${h.pieces} | ${h.requirements} | ${h.composition} | ${h.colour} | ${h.signage} | ${h.practicality} | **${h.overall}** |`),
  '', ...history.map(h => `**Round ${h.round}:** ${h.verdict}`)].join('\n');
fs.writeFileSync(path.join(RUN, 'summary.md'), md);
log('done → ' + path.join(RUN, 'summary.md'));
