// Design tools for the site agent (docs/22): an agent proposes variants of a base.json, this runs the planner on each and
// reports what came out (gates, connections, crossings, ground, materials, a map). The agent never edits code or the
// requirements in the repo: variants live in the session directory, and only the knobs below can change.
// Usage (from tools/planner):
//   node design.mjs init <session> --base requirements/l1-logistics.json --save <file.sav> --viewer ../viewer/runs/<name> [--site HUB]
//   node design.mjs knobs <session>                    what a variant may set, with today's values
//   node design.mjs try <session> '<variant json>'     run one variant: its report (JSON) and the path of its site map (PNG)
//   node design.mjs sites <session> <x>,<y> [--radius 600] [--yaw 0|90|180|270]   flat, free plots for the module near a point
//   node design.mjs shot <session> <vid> [--caz 250] [--cel 0.9] [--cd 1.6]   a 3D view in the viewer (the server must run)
//   node design.mjs list <session>                     the variants so far, best (lowest rough cost) first
//   node design.mjs show <session> <vid>               one variant's full report
//   node design.mjs apply <session> <vid> --to <base.json>   (for a person) write the variant's knobs into a base.json
//   node design.mjs archive <session> [--keep vNN]     (for a person) move the other variants to <session>/archive and
//                                                      their viewer plans (d-<session>-vNN) to the viewer's plans-archive
import fs from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const PY = path.join(HERE, '.venv/bin/python');
const GD = process.env.SF_GAME_DATA || path.resolve(HERE, '../../references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json');
const argv = process.argv.slice(2);
const opt = (k, d = null) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
const [cmd, session] = argv;
const die = (m) => { console.log(JSON.stringify({ error: m })); process.exit(2); };
if (!cmd || !session) die('usage: node design.mjs init|knobs|try|sites|shot|list|show <session> ...');
if (!/^[A-Za-z0-9_-]{1,40}$/.test(session)) die('session: letters, digits, _ and - only');
const SDIR = path.join(HERE, 'runs', 'design', session);
const cfgPath = path.join(SDIR, 'session.json');
const readJ = (f) => JSON.parse(fs.readFileSync(f, 'utf8'));
const run = (cmd_, args, opts = {}) => spawnSync(cmd_, args, { encoding: 'utf8', cwd: HERE, maxBuffer: 64 << 20, timeout: 10 * 60 * 1000, ...opts });

if (cmd === 'init') {
  const base = opt('--base'), save = opt('--save'), viewer = opt('--viewer');
  if (!base || !viewer) die('init needs --base and --viewer (and --save for the stock check)');
  fs.mkdirSync(SDIR, { recursive: true });
  const cfg = { base: path.resolve(base), save: save ? path.resolve(save) : null, viewer: path.resolve(viewer), site: opt('--site', 'HUB'), created: new Date().toISOString() };
  fs.writeFileSync(cfgPath, JSON.stringify(cfg, null, 1));
  fs.copyFileSync(cfg.base, path.join(SDIR, 'base.json'));
  console.log(JSON.stringify({ session, dir: SDIR, ...cfg }));
  process.exit(0);
}
if (!fs.existsSync(cfgPath)) die(`no session ${session}: run init first`);
const cfg = readJ(cfgPath);
const base0 = readJ(path.join(SDIR, 'base.json'));

// ---------- the knobs: the only things a variant may change ----------
const num = (v, lo, hi) => typeof v === 'number' && Number.isFinite(v) && v >= lo && v <= hi;
const pt3 = (v) => Array.isArray(v) && v.length === 3 && num(v[0], -5000, 5000) && num(v[1], -5000, 5000) && num(v[2], -300, 1500);
const KNOBS = {
  hub: { what: 'the hub module site point [x, y, z] (world m; z = the floor: take it from sites)', now: (b) => b.hub,
    ok: pt3, set: (b, v) => { b.hub = v; } },
  yaw: { what: 'the module turned counter-clockwise on the map, 0 | 90 | 180 | 270. 0: intake and road exit west, rail south, trucks north',
    now: (b) => b.hubModule?.yaw ?? 0, ok: (v) => [0, 90, 180, 270].includes(v), set: (b, v) => { b.hubModule = { ...(b.hubModule || {}), yaw: v }; } },
  size: { what: 'module size: auto | S | M | L | XL (auto: the smallest with a bay per item)', now: (b) => b.hubModule?.size ?? 'auto',
    ok: (v) => ['auto', 'S', 'M', 'L', 'XL'].includes(v), set: (b, v) => { b.hubModule = { ...(b.hubModule || {}), size: v }; } },
  railEntry: { what: "which end of the siding the spur enters: east | west (the station stands at the other, dead end)", now: (b) => b.hubModule?.railEntry ?? 'east',
    ok: (v) => ['east', 'west'].includes(v), set: (b, v) => { b.hubModule = { ...(b.hubModule || {}), railEntry: v }; } },
  collectorAt: { what: "{source id: [x, y, z]}: where a source plant's collector belt starts (its edge where its dock belts merge)",
    now: (b) => Object.fromEntries((b.sources || []).filter((s) => s.collectorAt).map((s) => [s.id, s.collectorAt])),
    ok: (v, b) => v && typeof v === 'object' && Object.entries(v).every(([k, p]) => (b.sources || []).some((s) => s.id === k) && pt3(p)),
    set: (b, v) => { for (const [k, p] of Object.entries(v)) b.sources.find((s) => s.id === k).collectorAt = p; } },
  yards: { what: '{yard id: {at?: [x, y, z], via?: ["train"] | ["truck"]}}: move a yard or change how it is served',
    now: (b) => Object.fromEntries((b.yards || []).map((y) => [y.id, { at: y.at, via: y.via }])),
    ok: (v, b) => v && typeof v === 'object' && Object.entries(v).every(([k, y]) => (b.yards || []).some((x) => x.id === k) && y && typeof y === 'object'
      && Object.keys(y).every((q) => ['at', 'via'].includes(q)) && (y.at === undefined || pt3(y.at))
      && (y.via === undefined || (Array.isArray(y.via) && y.via.length === 1 && ['train', 'truck'].includes(y.via[0])))),
    set: (b, v) => { for (const [k, y] of Object.entries(v)) Object.assign(b.yards.find((x) => x.id === k), y); } },
  roads: { what: '{maxGrade (0.05-0.25), gorgeCost (0-5)}: truck road routing', now: (b) => b.roads || {},
    ok: (v) => v && typeof v === 'object' && Object.entries(v).every(([k, x]) => (k === 'maxGrade' && num(x, 0.05, 0.25)) || (k === 'gorgeCost' && num(x, 0, 5))),
    set: (b, v) => { b.roads = { ...(b.roads || {}), ...v }; } },
  note: { what: 'why you try this variant (kept in the report)', now: () => null, ok: (v) => typeof v === 'string' && v.length <= 600, set: () => {} },
};

function report(vid, vdir, variant) {
  const R = { id: vid, variant };
  const mpP = path.join(vdir, 'masterplan.json');
  if (!fs.existsSync(mpP)) return { ...R, pass: false, error: 'the master plan did not run', log: tailOf(path.join(vdir, 'base-log.txt')) };
  const mp = readJ(mpP), sum = fs.existsSync(path.join(vdir, 'base-summary.json')) ? readJ(path.join(vdir, 'base-summary.json')) : {};
  const sp = fs.existsSync(path.join(vdir, 'siteplan.json')) ? readJ(path.join(vdir, 'siteplan.json')) : {};
  const sid = cfg.site, site = mp.sites.find((s) => s.id === sid) || {};
  const fp = (sp.sites || []).find((s) => s.id === sid);
  const gates = Object.fromEntries(Object.entries(sum.gates || {}).map(([k, g]) => [k, g.pass ? 'pass' : `FAIL: ${(g.failed || []).join('; ')}`]));
  for (const [k, s] of Object.entries(sum.sites || {})) for (const g of ['G2', 'G4']) if (s[g]) gates[`${g} ${k}`] = s[g].pass ? 'pass' : `FAIL: ${(s[g].failed || []).join('; ')}`;
  const links = mp.links.filter((l) => [l.from, l.to].includes(sid) || (l.mode === 'rail' && l.forced)).map((l) => {
    const r = l.route || {};
    return { id: l.id, mode: l.mode, from: l.from, to: l.to, lengthM: l.lengthM, straightM: r.straightM ?? null, routed: !!l.points,
      gradeMax: r.steepestGrade ?? null, maxAboveGroundM: r.maxAboveGroundM ?? null, aboveGround8mM: r.aboveGround8mM ?? null, minRadiusM: r.minRadiusM ?? null,
      crossings: (l.crossings || []).map((c) => `${c.with} at (${Math.round(c.at[0])}, ${Math.round(c.at[1])})`), tier: l.tier ?? null, utilisation: l.utilisation ?? null };
  });
  const by = (m) => links.filter((l) => l.mode === m);
  const sumL = (ls) => Math.round(ls.reduce((a, l) => a + (l.lengthM || 0), 0));
  const cross = links.flatMap((l) => l.crossings.map((c) => ({ link: l.id, mode: l.mode, c })));
  const railX = cross.filter((x) => /rail/.test(x.c) && x.mode !== 'rail').length;
  const high = links.reduce((a, l) => a + (l.aboveGround8mM || 0), 0);
  const unrouted = links.filter((l) => ['belt', 'truck'].includes(l.mode) && !l.routed).map((l) => l.id);
  const g = fp?.ground || {};
  const fill = g.groundMin !== undefined ? Math.round((site.z - g.groundMin) * 10) / 10 : null;
  let stock = null;
  const pj = path.join(vdir, 'project.json');
  if (fs.existsSync(pj)) { const p = readJ(pj); stock = { total: p.bom?.total ? Object.fromEntries(Object.entries(p.bom.total).slice(0, 6)) : null }; }
  const pass = !!sum.pass;
  const cost = Math.round(sumL(by('belt')) + 1.5 * sumL(by('truck')) + 3 * sumL(by('rail')) + 100 * (cross.length - railX) + 300 * railX + 2 * high
    + 20 * Math.max(0, (fill ?? 0) - 6) + 500 * unrouted.length + (pass ? 0 : 5000));
  const warnings = (mp.warnings || []).filter((w) => !/vehicle build cost|is an input \(power.spareMW\)/.test(w));
  return { ...R, pass, roughCost: cost, roughCostNote: 'lower is better: belt m + 1.5 x road m + 3 x spur m + 100 a crossing (300 a road or belt over a rail) + 2 x m more than 8 m above the ground + fill over 6 m + 500 a link with no route; your judgement decides',
    gates, hub: { at: [site.x, site.y, site.z], yaw: site.module?.yaw ?? 0, size: site.module?.size ?? null, pad: fp ? [fp.x0, fp.x1, fp.y0, fp.y1] : null,
      ground: g, fillM: fill, note: 'fillM: floor z minus the lowest ground under the pad (foundations or fill there)' },
    totals: { beltM: sumL(by('belt')), roadM: sumL(by('truck')), spurM: sumL(by('rail')), crossings: cross.length, roadOrBeltOverRail: railX, aboveGround8mM: Math.round(high), unrouted },
    links, warnings, materials: stock };
}
const tailOf = (f) => (fs.existsSync(f) ? fs.readFileSync(f, 'utf8').slice(-1500) : null);
const variants = () => fs.readdirSync(SDIR).filter((d) => /^v\d+$/.test(d) && fs.existsSync(path.join(SDIR, d, 'report.json'))).sort();

if (cmd === 'knobs') {
  console.log(JSON.stringify(Object.fromEntries(Object.entries(KNOBS).map(([k, K]) => [k, { what: K.what, now: K.now(base0) }])), null, 1));
} else if (cmd === 'try') {
  let variant;
  try { variant = JSON.parse(argv[2] || ''); } catch { die("try needs the variant as JSON, e.g. '{\"yaw\": 90, \"note\": \"...\"}'"); }
  if (!variant || typeof variant !== 'object' || Array.isArray(variant)) die('the variant must be a JSON object');
  const bad = Object.keys(variant).filter((k) => !KNOBS[k]);
  if (bad.length) die(`unknown knobs ${bad.join(', ')}; allowed: ${Object.keys(KNOBS).join(', ')}`);
  const b = JSON.parse(JSON.stringify(base0));
  for (const [k, v] of Object.entries(variant)) { if (!KNOBS[k].ok(v, b)) die(`bad value for ${k}: ${KNOBS[k].what}`); KNOBS[k].set(b, v); }
  const nums = [SDIR, path.join(SDIR, 'archive')].flatMap((d) => (fs.existsSync(d) ? fs.readdirSync(d) : [])).filter((d) => /^v\d+$/.test(d)).map((d) => Number(d.slice(1)));
  const vid = `v${String(Math.max(0, ...nums) + 1).padStart(2, '0')}`;   // archived variants keep their numbers
  const vdir = path.join(SDIR, vid); fs.mkdirSync(vdir, { recursive: true });
  const bp = path.join(vdir, 'base.json'); fs.writeFileSync(bp, JSON.stringify(b, null, 1));
  const args = ['-I', path.join(HERE, 'base.py'), GD, bp, vdir, '--terrain', cfg.viewer, ...(cfg.save ? ['--save', cfg.save] : [])];
  const r = run(PY, args);
  fs.writeFileSync(path.join(vdir, 'run.log'), (r.stdout || '') + (r.stderr || ''));
  const rep = report(vid, vdir, variant);
  if (fs.existsSync(path.join(vdir, 'masterplan.json'))) {
    const png = path.join(vdir, 'site-map.png');
    const m = run(PY, ['-I', path.join(HERE, 'studies', 'site-map.py'), vdir, cfg.viewer, png, '--site', cfg.site]);
    rep.map = fs.existsSync(png) ? png : null; if (!rep.map) rep.mapError = (m.stderr || '').slice(-400);
  }
  fs.writeFileSync(path.join(vdir, 'report.json'), JSON.stringify(rep, null, 1));
  console.log(JSON.stringify(rep, null, 1));
} else if (cmd === 'sites') {
  const [x, y] = (argv[2] || '').split(',').map(Number);
  if (!num(x, -5000, 5000) || !num(y, -5000, 5000)) die('sites needs <x>,<y>');
  const yaw = Number(opt('--yaw', base0.hubModule?.yaw ?? 0)), radius = Number(opt('--radius', 600));
  if (![0, 90, 180, 270].includes(yaw) || !num(radius, 50, 3000)) die('--yaw 0|90|180|270, --radius 50-3000');
  const v1 = path.join(SDIR, 'v01', 'masterplan.json');   // the hub's items (for the auto size) from the first variant
  const nItems = fs.existsSync(v1) ? Object.keys(readJ(v1).sites.find((s) => s.id === cfg.site)?.items || {}).length : 20;
  const py = run(PY, ['-I', '-c', `import sys, json; sys.path.insert(0, ${JSON.stringify(HERE)}); import hub
s = {"x": 0.0, "y": 0.0, "z": 0.0, "items": {str(i): 1 for i in range(${nItems})}, "module": dict(${JSON.stringify(base0.hubModule || {})}, yaw=${yaw})}
g = hub.geometry(s); p = g["pad"]; print(json.dumps([p["x1"] - p["x0"], p["y1"] - p["y0"], (p["x0"] + p["x1"]) / 2, (p["y0"] + p["y1"]) / 2]))`]);
  if (py.status !== 0) die((py.stderr || '').slice(-400));
  const [pl, pw, pcx, pcy] = JSON.parse(py.stdout.trim());
  const fsr = run(PY, ['-I', path.join(HERE, 'studies', 'find-site.py'), GD, cfg.viewer, '--near', `${x},${y}`, '--size', `${pl},${pw}`, '--radius', String(radius), '--top', '6', '--json']);
  if (fsr.status !== 0) die((fsr.stderr || '').slice(-400));
  const plots = JSON.parse(fsr.stdout).map((p) => ({ ...p, hub: [p.center[0] - pcx, p.center[1] - pcy, p.center[2]] }));
  console.log(JSON.stringify({ yaw, padM: [pl, pw], note: 'hub: the site point to put in the variant (the pad centre is offset from it); approximate terrain', plots }, null, 1));
} else if (cmd === 'shot') {
  const vid = argv[2]; if (!/^v\d+$/.test(vid || '') || !fs.existsSync(path.join(SDIR, vid, 'masterplan.json'))) die('shot needs a variant id that ran');
  const caz = Number(opt('--caz', 250)), cel = Number(opt('--cel', 0.9)), cd = Number(opt('--cd', 1.6));
  if (![caz, cel, cd].every(Number.isFinite)) die('--caz, --cel, --cd are numbers');
  const name = `d-${session}-${vid}`;
  const pl = run('node', [path.join(HERE, '..', 'viewer', 'plans.mjs'), path.join(SDIR, vid), cfg.viewer, '--name', name]);
  if (pl.status !== 0) die(`plans.mjs: ${(pl.stderr || pl.stdout).slice(-400)}`);
  const png = path.join(SDIR, vid, `shot-${caz}-${cel}.png`);
  const sh = run('node', [path.join(HERE, '..', 'viewer', 'shot.mjs'), png, '--query', `plan=${name}&ppkg=${cfg.site}&caz=${caz}&cel=${cel}&cd=${cd}`], { timeout: 180000 });
  const last = (sh.stdout || '').trim().split('\n').pop() || '';
  console.log(JSON.stringify({ shot: fs.existsSync(png) ? png : null, viewer: last.slice(0, 400), note: 'needs the viewer server on 127.0.0.1:8649 serving this viewer run (node tools/viewer/serve.mjs <viewer-run>)' }));
} else if (cmd === 'apply') {   // for a person, not the agent: write a variant's knobs into a base.json
  const vid = argv[2], to = opt('--to');
  if (!/^v\d+$/.test(vid || '') || !to || !fs.existsSync(path.join(SDIR, vid, 'report.json'))) die('apply <session> <vid> --to <base.json>');
  const variant = readJ(path.join(SDIR, vid, 'report.json')).variant, b = readJ(to);
  for (const [k, v] of Object.entries(variant)) { if (!KNOBS[k]?.ok(v, b)) die(`bad value for ${k}`); KNOBS[k].set(b, v); }
  fs.writeFileSync(to, JSON.stringify(b, null, 1) + '\n');
  console.log(JSON.stringify({ applied: variant, to }));
} else if (cmd === 'archive') {   // for a person: keep one variant (or none) in view, move the rest aside; nothing is deleted
  const keep = opt('--keep');
  if (keep !== null && !/^v\d+$/.test(keep)) die('--keep vNN');
  const adir = path.join(SDIR, 'archive');
  const plansDir = path.join(cfg.viewer, 'plans'), vadir = path.join(cfg.viewer, 'plans-archive');
  const idxF = path.join(plansDir, 'index.json'), aidxF = path.join(vadir, 'index.json');
  let idx = fs.existsSync(idxF) ? readJ(idxF) : [];
  const aidx = fs.existsSync(aidxF) ? readJ(aidxF) : [];
  const moved = [], plans = [];
  for (const v of fs.readdirSync(SDIR).filter((d) => /^v\d+$/.test(d) && d !== keep)) {
    fs.mkdirSync(adir, { recursive: true });
    fs.renameSync(path.join(SDIR, v), path.join(adir, v)); moved.push(v);
    const name = `d-${session}-${v}`;
    if (fs.existsSync(path.join(plansDir, name))) {
      fs.mkdirSync(vadir, { recursive: true });
      fs.renameSync(path.join(plansDir, name), path.join(vadir, name)); plans.push(name);
    }
    aidx.push(...idx.filter((e) => e.name === name)); idx = idx.filter((e) => e.name !== name);
  }
  fs.writeFileSync(idxF, JSON.stringify(idx, null, 1));
  if (aidx.length) fs.writeFileSync(aidxF, JSON.stringify(aidx, null, 1));
  console.log(JSON.stringify({ kept: keep, archived: moved, viewerPlansArchived: plans, to: adir }));
} else if (cmd === 'list') {
  const rows = variants().map((v) => readJ(path.join(SDIR, v, 'report.json')))
    .map((r) => ({ id: r.id, pass: r.pass, roughCost: r.roughCost, variant: r.variant, totals: r.totals, fillM: r.hub?.fillM }))
    .sort((a, b) => a.roughCost - b.roughCost);
  console.log(JSON.stringify(rows, null, 1));
} else if (cmd === 'show') {
  const vid = argv[2]; const f = path.join(SDIR, vid || '', 'report.json');
  if (!/^v\d+$/.test(vid || '') || !fs.existsSync(f)) die('show needs a variant id');
  console.log(fs.readFileSync(f, 'utf8'));
} else die(`unknown command ${cmd}`);
