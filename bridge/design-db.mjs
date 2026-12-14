import {readFile, readdir, rename, rm} from 'node:fs/promises';
import {randomUUID} from 'node:crypto';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const stack = fileURLToPath(new URL('../references/satisfactory-monitoring/', import.meta.url));

const exec = promisify(execFile);
const planner = new URL('../tools/planner/', import.meta.url);
const catalog = fileURLToPath(new URL('../references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json', import.meta.url));

async function constructionCost(round) {
  const output = new URL('construction-bom.json', round);
  try {
    return JSON.parse(await readFile(output, 'utf8'));
  } catch (error) {
    if (error.code !== 'ENOENT') throw error;
  }
  const tiles = new URL('blueprints/', round);
  const files = await readdir(tiles).catch(error => {
    if (error.code === 'ENOENT') return [];
    throw error;
  });
  if (!files.some(name => name.endsWith('.sbp'))) return null;
  const temporary = new URL('construction-bom-' + randomUUID() + '.tmp', round);
  try {
    await exec(process.execPath, [fileURLToPath(new URL('bom.mjs', planner)), catalog,
      fileURLToPath(tiles), '--out', fileURLToPath(temporary)]);
    await rename(temporary, output);
    return JSON.parse(await readFile(output, 'utf8'));
  } finally {
    await rm(temporary, {force: true});
  }
}

export async function recordJob({ id, source, status, detail }) {
  if (typeof id !== 'string' || !id.length) throw new TypeError('Expected a job ID');
  for (const value of [source, status, detail]) {
    if (value != null && typeof value !== 'string') throw new TypeError('Expected text job fields');
  }
  // The base64 alphabet contains no SQL quotes or psql metacommands.
  let production_plan = null;
  let construction_bom = null;
  if (['ready','needs review'].includes(status) && /^[0-9a-f-]{36}$/i.test(id)) {
    const round = new URL('runs/designer/' + id + '/round-1/', planner);
    const plan = new URL('plan.json', round);
    try { production_plan = JSON.parse(await readFile(plan, 'utf8')); }
    catch (error) { if (error.code !== 'ENOENT') throw error; }
    try { construction_bom = await constructionCost(round); }
    catch (error) { console.error('Could not price blueprint tiles for', id, error.message); }
  }
  const payload = Buffer.from(JSON.stringify({ id, source, status, detail, production_plan, construction_bom })).toString('base64');
  const sql = `
    INSERT INTO public.blueprint_jobs (id, source, status, detail, production_plan, construction_bom)
    SELECT id, source, status, detail, production_plan, construction_bom
    FROM jsonb_to_record(convert_from(decode('${payload}', 'base64'), 'UTF8')::jsonb)
      AS job(id text, source text, status text, detail text, production_plan jsonb, construction_bom jsonb)
    ON CONFLICT (id) DO UPDATE SET source = EXCLUDED.source,
      status = EXCLUDED.status, detail = EXCLUDED.detail, production_plan = EXCLUDED.production_plan, construction_bom = EXCLUDED.construction_bom, updated_at = now()
    WHERE (blueprint_jobs.source, blueprint_jobs.status, blueprint_jobs.detail, blueprint_jobs.production_plan, blueprint_jobs.construction_bom)
      IS DISTINCT FROM (EXCLUDED.source, EXCLUDED.status, EXCLUDED.detail, EXCLUDED.production_plan, EXCLUDED.construction_bom);
  `;
  await designerSql(sql);
}

export async function designerSql(sql) {
  const proc = spawn('docker', ['compose', 'exec', '-T', 'postgres', 'psql',
    '-X', '-qAt', '-v', 'ON_ERROR_STOP=1', '-U', 'postgres', '-d', 'postgres'], {
    cwd: stack, stdio: ['pipe', 'pipe', 'pipe'],
  });
  return new Promise((resolve, reject) => {
    let output = '';
    proc.stdout.setEncoding('utf8').on('data', chunk => { output += chunk; });
    let error = '';
    proc.stderr.setEncoding('utf8').on('data', chunk => { error += chunk; });
    proc.on('error', reject);
    proc.stdin.on('error', reject);
    proc.on('close', code => code === 0 ? resolve(output.trim()) : reject(new Error(error.trim() || 'psql failed')));
    proc.stdin.end(sql);
  });
}
