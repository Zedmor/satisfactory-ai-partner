import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { once } from 'node:events';
import { frmClient, navigator, navigationServer } from './navigation.mjs';

const selection = { session: 'Save', pioneer: 'selected', item: 'Item_C', site: 'Container_C_1' };
const player = { ID: 'selected', Name: 'Pioneer Two', Online: true, Dead: false, location: { x: 0, y: 0, z: 0 } };
const building = {
  ID: selection.site, Name: 'Storage Container', location: { x: -1000, y: 1000, z: 600 },
  Inventory: [{ ClassName: selection.item, Name: 'Circuit Board', Amount: 2 }],
};

async function listen(t, server) {
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => new Promise(resolve => { server.close(resolve); server.closeAllConnections(); }));
  return 'http://127.0.0.1:' + server.address().port;
}

async function fixture(t) {
  const data = {
    getSessionInfo: { SessionName: 'Save', IsPaused: false }, getPlayer: [player], getStorageInv: [building],
    getFactory: [], getExtractor: [], getTrainStation: [], getTruckStation: [],
    createPing: [], sendChatMessage: [{ IsSent: true }],
  };
  const writes = [];
  const mock = createServer(async (req, res) => {
    const path = req.url.slice(1);
    if (req.method === 'POST') {
      if (req.headers['x-frm-authorization'] !== 'test-token') return res.writeHead(401).end();
      const raw = [];
      for await (const chunk of req) raw.push(chunk);
      writes.push([path, JSON.parse(Buffer.concat(raw))]);
    }
    res.writeHead(200, { 'Content-Type': 'application/json' });
    const value = typeof data[path] === 'function' ? data[path]() : data[path];
    res.end(JSON.stringify(value));
  });
  let clock = 0;
  const url = await listen(t, mock);
  return { data, writes, server: url, navigate: navigator(frmClient(url, () => 'test-token'), () => clock),
    advance() { clock += 3100; } };
}

test('multiplayer selects second living pioneer, issues world XYZ ping and named public directions', async t => {
  const f = await fixture(t);
  f.data.getPlayer = [{ ...player, ID: 'host', Name: 'Host', location: building.location }, player];
  assert.equal((await f.navigate(selection)).ok, true);
  assert.deepEqual(f.writes, [
    ['createPing', building.location],
    ['sendChatMessage', { sender: 'Foreman', message: 'Pioneer Two, Circuit Board → Storage Container · SW 225° · 14 m · 6 m up' }],
  ]);
});

test('concurrent clicks and immediate duplicates coalesce; explicit resend after cooldown works', async t => {
  const f = await fixture(t);
  const results = await Promise.all([f.navigate(selection), f.navigate({ ...selection })]);
  assert.deepEqual(results[0], results[1]);
  await f.navigate(selection);
  assert.equal(f.writes.length, 2);
  f.advance();
  await f.navigate(selection);
  assert.equal(f.writes.length, 4);
});

test('chat rejection retains confirmed ping on retry; coincident XY omits bearing', async t => {
  const f = await fixture(t);
  f.data.getPlayer = [{ ...player, location: { ...building.location, z: 1200 } }];
  f.data.sendChatMessage = [{ IsSent: false }];
  const partial = await f.navigate(selection);
  assert.equal(partial.ok, false);
  assert.match(partial.message, /Waypoint sent.*chat was unconfirmed/);
  f.advance();
  f.data.sendChatMessage = { IsSent: true };
  const repaired = await f.navigate(selection);
  assert.equal(repaired.ok, true);
  assert.match(repaired.message, /same XY · 0 m · 6 m down/);
  assert.deepEqual(f.writes.map(([path]) => path), ['createPing', 'sendChatMessage', 'sendChatMessage']);
});

test('FRM first-controller error survives HTTP 200 and stops chat', async t => {
  const f = await fixture(t);
  f.data.createPing = [{ error: 'No player connected.' }];
  const result = await f.navigate(selection);
  assert.equal(result.ok, false);
  assert.equal(result.status, 409);
  assert.match(result.message, /no first player controller/);
  assert.equal(f.writes.length, 1);
});

test('paused, switched session, dead, offline and mismatched pioneer cannot trigger writes', async t => {
  const f = await fixture(t);
  f.data.getSessionInfo.IsPaused = true;
  assert.equal((await f.navigate(selection)).status, 409);
  f.advance();
  let reads = 0;
  f.data.getSessionInfo = () => ({ SessionName: ++reads === 1 ? 'Save' : 'Different', IsPaused: false });
  assert.equal((await f.navigate(selection)).status, 409);
  f.data.getSessionInfo = { SessionName: 'Save', IsPaused: false };
  for (const change of [{ Dead: true }, { Online: false }, { ID: 'other' }]) {
    f.advance();
    f.data.getPlayer = [{ ...player, ...change }];
    assert.equal((await f.navigate(selection)).status, 409);
  }
  assert.deepEqual(f.writes, []);
});

test('site and item must match a live eligible inventory or product; train platforms use platform coordinates', async t => {
  const f = await fixture(t);
  for (const change of [{ site: 'stale' }, { item: 'other' }]) {
    assert.equal((await f.navigate({ ...selection, ...change })).status, 404);
  }
  f.data.getStorageInv = [{ ...building, Inventory: [{ ...building.Inventory[0], Amount: 0 }] }];
  assert.equal((await f.navigate(selection)).status, 404);
  assert.deepEqual(f.writes, []);
  f.advance();
  f.data.getTrainStation = [{ Name: 'North', CargoInventory: [building] }];
  assert.match((await f.navigate(selection)).message, /North \/ Storage Container/);
  assert.deepEqual(f.writes[0], ['createPing', building.location]);
});

test('local HTTP route requires trusted Host, Grafana origin, JSON and exact selection fields', async t => {
  const f = await fixture(t);
  const url = await listen(t, navigationServer(f.navigate)) + '/ping';
  const headers = { Origin: 'http://localhost:3030', 'Content-Type': 'application/json', Host: 'localhost:3032' };
  // Use node:http so the test can send the production Host to an ephemeral test port.
  const { request } = await import('node:http');
  const send = (method, h, body) => new Promise((resolve, reject) => {
    const req = request(url, { method, headers: h }, res => {
      const chunks = [];
      res.on('data', c => chunks.push(c));
      res.on('end', () => resolve({ status: res.statusCode, headers: res.headers, body: Buffer.concat(chunks).toString() }));
    });
    req.on('error', reject);
    req.end(body);
  });
  for (const [patch, code] of [[{ Origin: 'https://example.org' }, 403], [{ Origin: 'null' }, 403],
      [{ Host: 'example.org:3032' }, 403], [{ 'Content-Type': 'text/plain' }, 415]]) {
    assert.equal((await send('POST', { ...headers, ...patch }, JSON.stringify(selection))).status, code);
  }
  const preflight = await send('OPTIONS', { ...headers, Origin: 'http://127.0.0.1:3030',
    'Access-Control-Request-Method': 'POST', 'Access-Control-Request-Headers': 'Content-Type' });
  assert.equal(preflight.status, 204);
  assert.equal(preflight.headers['access-control-allow-origin'], 'http://127.0.0.1:3030');
  const denied = await send('POST', headers, JSON.stringify({ ...selection, x: 9, y: 0, z: 9 }));
  assert.equal(denied.status, 400);
  assert.equal(JSON.parse(denied.body).ok, false);
  assert.deepEqual(f.writes, []);
  const sent = await send('POST', headers, JSON.stringify(selection));
  assert.equal(sent.status, 200);
  assert.equal(JSON.parse(sent.body).ok, true);
});

test('stock pins the configured server and resolves only live storage rows for the material', async t => {
  const f = await fixture(t);
  const row = { ...selection, server: f.server };
  await assert.rejects(f.navigate({ ...row, server: 'http://other' }, true), /configured live FRM/);
  f.data.getFactory = [building];
  f.data.getStorageInv = [{ ...building, Inventory: [] }];
  assert.equal((await f.navigate(row, true)).status, 404);
  assert.deepEqual(f.writes, []);
  assert.equal((await f.navigate({ ...row, item: '__all_stock__' }, true)).ok, true);
  f.advance();
  f.data.getStorageInv = [building];
  assert.equal((await f.navigate(row, true)).ok, true);
  assert.deepEqual(f.writes[2], ['createPing', building.location]);
});

test('locator resolves live stock, moves one marker, and removes it after stock disappears', async t => {
  const { locatorMarkers } = await import('./navigation.mjs');
  const f = await fixture(t);
  f.data.getMapMarkers = [{ ID: 'handmade' }];
  const writes = [];
  const marker = locatorMarkers(frmClient(f.server, () => 'test-token'), async params => {
    writes.push(params);
    f.data.getMapMarkers = f.data.getMapMarkers.filter(pin => pin.ID !== params.id);
    if (params.action === 'place') f.data.getMapMarkers.push({ ID: params.id, Name: params.label,
      CompassViewDistance: 'CVD_Always', location: params.location });
  });
  const scope = { session: selection.session, pioneer: selection.pioneer };
  await assert.rejects(marker({ ...selection, location: player.location }, 'place'), /Select a session/);
  await assert.rejects(marker({ ...selection, site: 'gone' }, 'place'), /no longer holds/);
  assert.equal((await marker(selection, 'place')).ok, true);
  f.data.getStorageInv = [{ ...building, ID: 'other', location: player.location }];
  assert.equal((await marker({ ...selection, site: 'other' }, 'place')).ok, true);
  assert.equal(writes[0].id, writes[1].id);
  assert.deepEqual(writes[1].location, player.location);
  f.data.getStorageInv = [];
  assert.match((await marker(scope, 'status')).message, /Circuit Board/);
  assert.equal((await marker(scope, 'remove')).ok, true);
  assert.deepEqual(f.data.getMapMarkers, [{ ID: 'handmade' }]);
  assert.equal((await marker(scope, 'remove')).ok, true);
  assert.equal(writes.length, 4);
});
