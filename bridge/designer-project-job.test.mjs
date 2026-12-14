import test from 'node:test';
import assert from 'node:assert/strict';
import { execFile, fork } from 'node:child_process';
import { once } from 'node:events';
import { request } from 'node:http';
import { copyFile, mkdir, mkdtemp, readFile, readdir, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { promisify } from 'node:util';

const exec = promisify(execFile);
const origin = 'http://localhost:3031';

test('browser jobs use the selected tier and register atomically with their expansion project', async t => {
  let bin;
  try { bin = (await exec('pg_config', ['--bindir'])).stdout.trim(); }
  catch (e) { if (e.code === 'ENOENT') return t.skip('PostgreSQL tools unavailable'); throw e; }
  const dir = await mkdtemp(path.join(tmpdir(), 'designer-job-'));
  const db = path.join(dir, 'db');
  const bridge = path.join(dir, 'bridge');
  const planner = path.join(dir, 'tools/planner');
  const jobRoot = path.join(planner, 'runs/designer');
  const children = [];
  let started = false;
  t.after(async () => {
    for (const child of children) {
      if (child.exitCode === null && child.signalCode === null) {
        const exit = once(child, 'exit');
        child.kill();
        await exit;
      }
    }
    if (started) await exec(path.join(bin, 'pg_ctl'), ['-D', db, '-m', 'fast', '-w', 'stop']);
    await rm(dir, { recursive: true, force: true });
  });
  try { await exec(path.join(bin, 'initdb'), ['-D', db, '-A', 'trust', '--no-locale', '--encoding=UTF8']); }
  catch (e) { if (e.code === 'ENOENT') return t.skip('PostgreSQL server tools unavailable'); throw e; }
  await exec(path.join(bin, 'pg_ctl'), ['-D', db, '-l', path.join(dir, 'db.log'), '-o', "-c listen_addresses='' -k " + dir, '-w', 'start']);
  started = true;
  const psql = path.join(bin, 'psql');
  const args = ['-h', dir, '-d', 'postgres', '-XqAt', '-v', 'ON_ERROR_STOP=1'];
  const sql = async query => (await exec(psql, [...args, '-c', query])).stdout.trim();
  for (const name of ['schema', 'expansion']) {
    await sql(await readFile(new URL('../infra/designer/' + name + '.sql', import.meta.url), 'utf8'));
  }
  await sql("INSERT INTO expansion_projects(id,title,brief) VALUES ('sample','Iron & Steel','keep me')");

  await mkdir(bridge);
  await mkdir(path.join(dir, 'references/satisfactory-monitoring'), { recursive: true });
  await mkdir(path.join(planner, 'requirements'), { recursive: true });
  for (const name of ['designer-server', 'designer', 'job-page', 'design-db', 'project-store', 'project-editor', 'project-capacity']) {
    await copyFile(new URL('./' + name + '.mjs', import.meta.url), path.join(bridge, name + '.mjs'));
  }
  await copyFile(new URL('../tools/planner/requirements/hmf-2.json', import.meta.url), path.join(planner, 'requirements/hmf-2.json'));
  await writeFile(path.join(dir, 'docker'), '#!/bin/sh\nexec "$TEST_PSQL" -h "$TEST_SOCKET" -d postgres -XqAt -v ON_ERROR_STOP=1\n', { mode: 0o755 });
  // Exercise the real routes and persistence while keeping both listeners and the worker local to the fixture.
  const bootstrap = path.join(dir, 'test-listener.mjs');
  await writeFile(bootstrap, `import { Server } from 'node:http';
    const listen = Server.prototype.listen;
    Server.prototype.listen = function(port, ...args) {
      this.once('listening', () => process.send(this.address().port));
      return listen.call(this, 0, ...args);
    };`);
  await writeFile(path.join(planner, 'ipp.mjs'), `import { writeFile } from 'node:fs/promises';
    import path from 'node:path';
    const dir = process.argv[process.argv.indexOf('--out') + 1];
    await writeFile(path.join(dir, 'summary.md'), 'Final gates: '+JSON.stringify(
      Object.fromEntries(['G1','G2','G3','G4'].map(k => [k, {pass:true}]))));`);
  async function start() {
    const child = fork(path.join(bridge, 'designer-server.mjs'), {
      execArgv: ['--import', bootstrap], env: {...process.env, PATH: dir + ':' + process.env.PATH, TEST_PSQL: psql, TEST_SOCKET: dir},
    });
    children.push(child);
    const [port] = await once(child, 'message');
    return 'http://127.0.0.1:' + port;
  }
  const [one, two] = await Promise.all([start(), start()]);
  // Use the normal Host/Origin pair even though this private listener uses an ephemeral port.
  function http(url, method, headers, body) {
    return new Promise((resolve,reject) => {
      const req = request(url, {method, headers: {Host:'localhost:3031', ...headers}}, res => {
        const chunks = [];
        res.on('data', chunk => chunks.push(chunk));
        res.on('end', () => resolve(new Response(Buffer.concat(chunks), {status:res.statusCode, headers:res.headers})));
        res.on('error', reject);
      });
      req.on('error', reject);
      req.end(body);
    });
  }
  const get = (base, route) => http(base + route, 'GET', {});
  const post = (base, fields, api = false) => http(base + '/jobs', 'POST',
    api ? {'Content-Type':'application/json'} : {Origin:origin,'Content-Type':'application/x-www-form-urlencoded'},
    api ? JSON.stringify(fields) : new URLSearchParams(fields).toString());
  const form = await (await get(one, '/?project=sample')).text();
  assert.match(form, /Iron &amp; Steel/);
  assert.match(form, /name="revision" value="1"/);
  assert.match(form, /value="mk2" selected/);
  assert.match(await (await get(two, '/')).text(), /value="mk3" selected/);
  assert.equal((await get(one, '/?project=absent')).status, 404);
  assert.equal((await post(one, {project:'sample', designer:'mk1'})).status, 400);
  assert.equal((await post(one, {designer:'bad'})).status, 400);
  const fields = {project:'sample', revision:'1', target:'Rotor', rate:'4'};
  const responses = await Promise.all([post(one, fields), post(two, fields)]);
  assert.deepEqual(responses.map(r=>r.status).sort(), [303,409]);
  const id = new URL(responses.find(r=>r.status===303).headers.get('location')).pathname.split('/')[2];
  assert.equal(await sql("SELECT revision || '/' || job_ids[1] || '/' || brief FROM expansion_projects"), '2/'+id+'/keep me');
  assert.deepEqual(await readdir(jobRoot), [id]);

  async function verifyJob(id, designer, size) {
    const request = JSON.parse(await readFile(path.join(jobRoot, id, 'request.json')));
    assert.equal(request.designer, designer);
    assert.deepEqual(request.must.filter(s=>s.includes('Blueprint Designer')),
      [`Each tile blueprint fits the Mk${designer.slice(2)} Blueprint Designer (${size} m cube)`]);
    for (let i=0; i<100; i++) {
      if (await sql(`SELECT status FROM blueprint_jobs WHERE id='${id}'`)==='ready') return request;
      await delay(20);
    }
    assert.fail('Worker did not finish');
  }
  assert.equal((await verifyJob(id, 'mk2', 40)).expansionProject, 'sample');
  assert.equal((await post(one, fields)).status, 409);
  const chosen = await post(one, {...fields, revision:'2', designer:'mk1'});
  assert.equal(chosen.status, 303);
  await verifyJob(new URL(chosen.headers.get('location')).pathname.split('/')[2], 'mk1', 32);

  await sql("UPDATE expansion_projects SET job_ids=array_fill('old'::text,ARRAY[63]), revision=4");
  const last = await post(one, {...fields, revision:'4', designer:'mk3'});
  assert.equal(last.status, 303);
  await verifyJob(new URL(last.headers.get('location')).pathname.split('/')[2], 'mk3', 48);
  assert.equal((await post(one, {...fields, revision:'5'})).status, 409);
  assert.match(await (await get(one, '/?project=sample')).text(), /already has 64/);
  assert.equal(await sql("SELECT revision || '/' || cardinality(job_ids) FROM expansion_projects"), '5/64');
  assert.equal((await post(one, {...fields, project:'absent'})).status, 404);

  const standalone = await post(one, {});
  assert.equal(standalone.status, 303);
  const unlinked = await verifyJob(new URL(standalone.headers.get('location')).pathname.split('/')[2], 'mk3', 48);
  assert.equal(unlinked.expansionProject, undefined);
  assert.equal(unlinked.target, 'Heavy Modular Frame');
  assert.equal(unlinked.ratePerMin, 2);

  for (const source of ['game','discord']) {
    const r = await post(one, {source, target:'Motor', rate:2}, true);
    assert.equal(r.status, 202);
    const job = (await r.json()).message.match(/Design started: ([\w-]+)/)[1];
    assert.equal((await verifyJob(job, 'mk3', 48)).expansionProject, undefined);
  }
  // Failure of the job INSERT must roll the revision and link back as well.
  await sql("UPDATE expansion_projects SET job_ids='{}',revision=8; ALTER TABLE blueprint_jobs ADD CHECK (source <> 'grafana') NOT VALID");
  assert.equal((await post(one, {...fields, revision:'8'})).status, 500);
  assert.equal(await sql("SELECT revision || '/' || cardinality(job_ids) FROM expansion_projects"), '8/0');
  assert.equal(await sql("SELECT count(*) FROM blueprint_jobs WHERE status='running'"), '0');
  for (const id of await readdir(jobRoot)) {
    assert.notEqual(JSON.parse(await readFile(path.join(jobRoot,id,'job.json'))).status, 'running');
  }
});
