import test from 'node:test';
import assert from 'node:assert/strict';
import { execFile, spawn } from 'node:child_process';
import { promisify } from 'node:util';
import { createServer } from 'node:http';
import { once } from 'node:events';
import { mkdtemp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import { projectStore } from './project-store.mjs';
import { projectRoute } from './project-editor.mjs';
import { capacityCsv, parseCapacity } from './project-capacity.mjs';

const exec = promisify(execFile);
const phaseCsv = new URL('../docs/factory-plans/phase-4/capacity.csv', import.meta.url);

test('Phase 4 import, quoted fields, and precise ledger round trip', async () => {
  const data = parseCapacity(await readFile(phaseCsv, 'utf8'));
  assert.equal(data.length, 64);
  assert.equal(data[0].item, 'Bauxite');
  const row = ['Forge', 'Plate "XL", 2', 'items', '1.000000000001', 'Press', '2', '1', '50', '0', '0', 'Ore A\nOre B', ''];
  assert.deepEqual(Object.values(parseCapacity(capacityCsv([row]))[0]), row);
  for (const edit of [{ 3: '-1' }, { 6: '1.5' }, { 9: '2147483648' }]) {
    assert.throws(() => parseCapacity(capacityCsv([Object.assign([...row], edit)])));
  }
  assert.throws(() => parseCapacity(capacityCsv([row, row])), /repeats an item/);
  assert.throws(() => parseCapacity(capacityCsv() + '\n"open'), /quoted field/);
});

test('local editor forms and concurrent saves against an isolated PostgreSQL cluster', async t => {
  let bin;
  try { bin = (await exec('pg_config', ['--bindir'])).stdout.trim(); }
  catch (e) { if (e.code === 'ENOENT') return t.skip('PostgreSQL development tools unavailable'); throw e; }
  const root = await mkdtemp(path.join(os.tmpdir(), 'project-form-'));
  const db = path.join(root, 'db');
  try {
    await exec(path.join(bin, 'initdb'), ['-D', db, '-A', 'trust', '--no-locale', '--encoding=UTF8']);
    await exec(path.join(bin, 'pg_ctl'), ['-D', db, '-l', path.join(root, 'pg.log'), '-o',
      "-c listen_addresses='' -k " + root, '-w', 'start']);
  } catch (e) {
    await rm(root, { recursive: true, force: true });
    if (e.code === 'ENOENT') return t.skip('PostgreSQL server tools unavailable');
    throw e;
  }
  t.after(async () => {
    await exec(path.join(bin, 'pg_ctl'), ['-D', db, '-m', 'fast', '-w', 'stop']);
    await rm(root, { recursive: true, force: true });
  });
  const sql = query => new Promise((resolve, reject) => {
    const p = spawn(path.join(bin, 'psql'), ['-h', root, '-d', 'postgres', '-XqAt', '-v', 'ON_ERROR_STOP=1']);
    let out = '', err = '';
    p.stdout.on('data', b => { out += b; });
    p.stderr.on('data', b => { err += b; });
    p.on('error', reject);
    p.on('close', code => code ? reject(new Error(err)) : resolve(out.trim()));
    p.stdin.end(query);
  });
  for (const name of ['schema', 'expansion', 'expansion']) {
    await sql(await readFile(new URL('../infra/designer/' + name + '.sql', import.meta.url), 'utf8'));
  }
  const ids = ['11111111-1111-1111-1111-111111111111', '22222222-2222-2222-2222-222222222222'];
  for (const id of ids) {
    await mkdir(path.join(root, id));
    await writeFile(path.join(root, id, 'job.json'), JSON.stringify({ id, title: '<Factory>' }));
    await sql(`INSERT INTO blueprint_jobs(id,status) VALUES ('${id}','ready')`);
  }
  const store = projectStore(root, sql);
  const server = createServer((req, res) => projectRoute(req, res, new URL(req.url, 'http://localhost'), store)
    .catch(e => { res.writeHead(500); res.end(e.message); }));
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => { server.closeAllConnections(); return new Promise(resolve => server.close(resolve)); });
  const origin = 'http://127.0.0.1:' + server.address().port;
  const page = '/projects/phase-4/edit';
  const post = (route, form, headers = {}) => fetch(origin + route, {
    method: 'POST', headers: { Origin: origin, ...headers }, redirect: 'manual', body: form,
  });
  const newPage = await (await fetch(origin + '/projects/new?var-session=test')).text();
  assert.match(newPage, /value="test"/);
  assert.equal((newPage.match(/name="verified"/g) || []).length, 11);
  assert.ok(newPage.includes('placeholder="e.g. test"'));
  assert.equal(await store.activeSession(), '');
  await sql("CREATE TABLE partner_stock_heartbeat(session_name text, scope text, sampled_at timestamptz);" +
    "INSERT INTO partner_stock_heartbeat VALUES ('Current','storage', now()), ('Old','storage', now()-interval '1 day')");
  assert.match(await (await fetch(origin + '/projects/new')).text(), /name="session_name" value="Current"/);
  await sql("INSERT INTO partner_stock_heartbeat VALUES ('Second','storage', now())");
  assert.equal(await store.activeSession(), '');
  for (const id of ids) assert.ok(newPage.includes('href="/jobs/' + id + '/"'));
  const f = new URLSearchParams({ id: 'phase-4', title: '<Factory & Co>', status: 'Draft', output: '1/min',
    verified: 'output', process_mw: '0', auxiliary_mw: '2.5', session_name: 'test', replace: 'yes', csv: await readFile(phaseCsv, 'utf8') });
  ids.forEach(id => f.append('job_ids', id));
  assert.equal((await post('/projects/new', f, { Origin: 'http://other' })).status, 403);
  assert.equal((await post('/projects/new', f, { 'Content-Type': 'text/plain' })).status, 415);
  const saved = await post('/projects/new', f);
  assert.equal(saved.status, 303, await saved.text());
  assert.equal(saved.headers.get('location'), 'http://localhost:3030/d/partner-expansion-project?var-project=phase-4');
  assert.equal((await post('/projects/new', f)).status, 409);
  const edit = await (await fetch(origin + page)).text();
  assert.match(edit, /&lt;Factory &amp; Co&gt;/);
  assert.match(edit, /name="verified" value="output" checked/);
  assert.deepEqual((await store.get('phase-4')).job_ids, ids);
  f.delete('id'); f.delete('verified'); f.delete('replace'); f.set('revision', '1');
  f.set('csv', 'deliberately ignored');
  f.set('job_ids', '33333333-3333-3333-3333-333333333333');
  assert.equal((await post(page, f)).status, 422);
  f.set('job_ids', ids[1]);
  assert.equal((await post(page, f)).status, 303);
  const record = await store.get('phase-4');
  assert.deepEqual(record.utilities, {process_mw: 0, auxiliary_mw: 2.5});
  assert.match(edit, /name="process_mw" value="0"/);
  assert.match(edit, /name="generation_mw" value=""/);
  for (const invalid of ['NaN', 'Infinity', '1e5000', '-5', '1e-999']) {
    f.set('process_mw', invalid);
    assert.equal((await post(page, f)).status, 422);
  }
  f.delete('process_mw'); f.set('water_return', '11'); f.set('water_gross', '10');
  assert.equal((await post(page, f)).status, 422);
  f.delete('water_gross');
  assert.equal(record.capacity.length, 64);
  assert.deepEqual(record.checks, {});
  assert.deepEqual(record.job_ids, [ids[1]]);
  f.set('revision', '2'); f.set('replace', 'yes');
  assert.equal((await post(page, f)).status, 422);
  assert.equal((await store.get('phase-4')).revision, 2);
  const choices = ['Copper', 'Iron'].map(item => {
    const form = new URLSearchParams(f);
    form.set('title', item);
    form.set('csv', capacityCsv([['Plant', item, 'items', '1', 'Constructor', '1', '1', '100', '0', '1', '', '']]));
    return form;
  });
  const race = await Promise.all(choices.map(form => post(page, form)));
  assert.deepEqual(race.map(r => r.status).sort(), [303, 409]);
  assert.match(await race.find(r => r.status === 409).text(), /latest revision/);
  const winner = await store.get('phase-4');
  assert.equal(winner.revision, 3);
  assert.deepEqual(winner.utilities, { auxiliary_mw: 2.5, water_return: 11 });
  assert.equal(winner.capacity.length, 1);
  assert.equal(winner.capacity[0][1], winner.title);
  f.set('revision', '3'); f.set('csv', capacityCsv());
  assert.equal((await post(page, f)).status, 303);
  assert.deepEqual((await store.get('phase-4')).capacity, []);
  assert.equal((await post('/projects/missing/edit', f)).status, 404);
  assert.equal((await fetch(origin + page, { method: 'PUT' })).status, 405);
  assert.equal((await post(page, 'x'.repeat(2 * 1024 * 1024 + 1), {
    'Content-Type': 'application/x-www-form-urlencoded',
  })).status, 413);
});
