import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { pathToFileURL } from 'node:url';
import { locatorId, gameMarker } from './locator-marker.mjs';
import { parseEnv } from 'node:util';

const origins = new Set(['http://localhost:3030', 'http://127.0.0.1:3030']);
const keys = ['session', 'pioneer', 'item', 'site'];
const locations = ['getStorageInv', 'getTruckStation', 'getTrainStation', 'getFactory', 'getExtractor'];
const directions = ['N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'];
const cooldown = 3000;

class Failure extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

function selection(body, stock, required = stock ? [...keys, 'server'] : keys) {
  if (!body || Array.isArray(body) || Object.keys(body).length !== required.length ||
      !required.every(k => typeof body[k] === 'string' && body[k].trim() && body[k].length <= 512 &&
        !/[\u0000-\u001f\u007f]/u.test(body[k]) && !['*', '__none__'].includes(body[k]))) {
    throw new Failure(400, 'Select a session, pioneer, item and individual building.');
  }
  return body;
}

function validXYZ(point) {
  return ['x', 'y', 'z'].every(k => Number.isFinite(point?.[k]));
}

function livePlayer(rows, id) {
  if (!Array.isArray(rows)) throw new Failure(502, 'Player telemetry is unavailable.');
  const online = rows.filter(p => p?.Online === true);
  const matches = online.filter(p => p.ID === id);
  const [player] = matches;
  if (matches.length !== 1 || player.Dead !== false || !validXYZ(player.location)) {
    throw new Failure(409, 'The selected pioneer must be online, alive and in the active session.');
  }
  return { name: player.Name || player.ID, location: player.location, addressee: online.length > 1 ? player.Name || player.ID : '' };
}

function findDestination(groups, { site, item }, stockOnly) {
  for (const [index, rows] of groups.entries()) {
    const route = locations[index];
    if (!Array.isArray(rows)) throw new Failure(502, 'Building telemetry is unavailable.');
    for (const building of rows) {
      const platforms = route === 'getTrainStation' ? building.CargoInventory ?? [] : [building];
      for (const actor of platforms) {
        if (actor?.ID !== site || !validXYZ(actor.location)) continue;
        if (stockOnly && item === '__all_stock__' && actor.Name) {
          return { location: actor.location, item: 'Storage', building: actor.Name };
        }
        const inventories = stockOnly ? [actor.Inventory] : [actor.Inventory, actor.InputInventory, actor.OutputInventory];
        // The locator also lists assigned products with zero current output.
        const product = stockOnly ? undefined : actor.production?.find(entry => entry.ClassName === item);
        const stock = inventories.flatMap(entries => entries ?? []).find(entry =>
          entry.ClassName === item && entry.Amount > 0);
        const match = product ?? stock;
        if (match?.Name && actor.Name) {
          const name = route === 'getTrainStation' ? building.Name + ' / ' + actor.Name : actor.Name;
          return { location: actor.location, item: match.Name, building: name };
        }
      }
    }
  }
  throw new Failure(404, 'That building no longer holds or produces the selected item.');
}

export function navigationLine(player, target, addressee = '') {
  const dx = target.location.x - player.x;
  const dy = target.location.y - player.y;
  const horizontal = Math.hypot(dx, dy) / 100;
  const elevation = Math.round((target.location.z - player.z) / 100);
  const bearing = (Math.atan2(dx, -dy) * 180 / Math.PI + 360) % 360;
  const direction = horizontal < 0.01 ? 'same XY' :
    directions[Math.round(bearing / 45) % 8] + ' ' + (Math.round(bearing) % 360) + '°';
  const height = elevation === 0 ? 'same elevation' :
    Math.abs(elevation) + ' m ' + (elevation > 0 ? 'up' : 'down');
  const clean = value => value.replace(/[\p{C}\r\n]+/gu, ' ').slice(0, 80);
  const prefix = addressee ? clean(addressee) + ', ' : '';
  return prefix + clean(target.item) + ' → ' + clean(target.building) + ' · ' + direction +
    ' · ' + Math.round(horizontal) + ' m · ' + height;
}

function sent(path, text) {
  if (!text.trim()) return path === 'createPing';
  let data;
  try { data = JSON.parse(text); } catch { return false; }
  if (Array.isArray(data)) {
    if (data.length === 0) return path === 'createPing';
    if (data.length !== 1) return false;
    [data] = data;
  }
  if (path === 'createPing' && /^no player connected\.?$/i.test(data?.error || '')) {
    throw new Failure(409, 'FRM has no first player controller to create a world ping.');
  }
  if (!data || typeof data !== 'object' || 'error' in data || 'Error' in data) return false;
  if (path === 'createPing' && !Object.keys(data).length) return true;
  return data.IsSent === true;
}

export function frmClient(source, readToken) {
  async function request(path, options) {
    return fetch(new URL('/' + path, source), {
      redirect: 'error', signal: AbortSignal.timeout(4500), ...options,
    });
  }
  return {
    source: new URL(source).origin,
    async read(path) {
      const response = await request(path);
      if (!response.ok) throw new Failure(502, 'FRM telemetry is unavailable.');
      return response.json();
    },
    async write(path, body) {
      const token = await readToken();
      if (!token) throw new Failure(503, 'FRM write authentication is unavailable.');
      const response = await request(path, { method: 'POST', headers: {
        'Content-Type': 'application/json', 'X-FRM-Authorization': token,
      }, body: JSON.stringify(body) });
      if (response.status === 401 || response.status === 403) {
        throw new Failure(502, 'FRM rejected the write credential.');
      }
      if (!response.ok || !sent(path, await response.text())) {
        throw new Failure(502, 'FRM did not confirm the request.');
      }
    },
  };
}

export function navigator(client, now = Date.now) {
  const recent = new Map();
  let inFlight;
  async function perform(body, entry, stock) {
    const verifySession = async () => {
      const info = await client.read('getSessionInfo');
      if (info?.SessionName !== body.session || info.IsPaused !== false) {
        throw new Failure(409, 'Select the active, unpaused game session.');
      }
    };
    await verifySession();
    const routes = stock ? ['getStorageInv'] : locations;
    const groups = await Promise.all(routes.map(route => client.read(route)));
    const target = findDestination(groups, body, stock);
    const player = livePlayer(await client.read('getPlayer'), body.pioneer);
    await verifySession();
    const message = navigationLine(player.location, target, player.addressee);
    if (!entry.pingSent) {
      const { x, y, z } = target.location;
      try {
        await client.write('createPing', { x, y, z });
      } catch (error) {
        throw new Failure(error.status || 502, 'Waypoint unconfirmed. ' +
          (error instanceof Failure ? error.message : 'FRM was unreachable.'));
      }
      entry.pingSent = true;
    }
    try {
      await client.write('sendChatMessage', { sender: 'Foreman', message });
    } catch {
      return { status: 200, ok: false, message: 'Waypoint sent. Foreman chat was unconfirmed; retry to send the directions only.' };
    }
    entry.pingSent = false;
    return { status: 200, ok: true, message: 'Waypoint sent. ' + message };
  }
  return async (body, stock = false) => {
    selection(body, stock);
    if (stock && body.server !== client.source) {
      throw new Failure(409, 'Select the configured live FRM server.');
    }
    const key = JSON.stringify([stock, ...keys.map(k => body[k])]);
    if (inFlight?.key === key) return inFlight.promise;
    if (inFlight) throw new Failure(429, 'Another waypoint is being sent. Try again in a moment.');
    const clock = now();
    for (const [k, entry] of recent) {
      if (!entry.pingSent && clock - entry.time >= cooldown) recent.delete(k);
    }
    const entry = recent.get(key) ?? { pingSent: false };
    if (entry.result && clock - entry.time < cooldown) return entry.result;
    // Keep partial deliveries until the user retries; never re-ping to repair chat.
    // Bound retained partials during a sustained chat outage.
    if (!recent.has(key) && recent.size >= 256) throw new Failure(429, 'Too many pending waypoints.');
    const promise = perform(body, entry, stock).catch(error => ({
      status: error instanceof Failure ? error.status : 502, ok: false,
      message: error instanceof Failure ? error.message : 'FRM telemetry is unavailable.',
    })).then(result => {
      recent.set(key, Object.assign(entry, { time: now(), result }));
      return result;
    }).finally(() => { inFlight = undefined; });
    inFlight = { key, promise };
    return promise;
  };
}

export function locatorMarkers(client, write = gameMarker) {
  let busy = false;
  return async function marker(body, action) {
    selection(body, false, action === 'place' ? keys : ['session', 'pioneer']);
    const mutate = action !== 'status';
    if (mutate && busy) throw new Failure(409, 'Another locator marker request is in progress.');
    if (mutate) busy = true;
    try {
      const info = await client.read('getSessionInfo');
      if (info?.SessionName !== body.session || info.IsPaused !== false) {
        throw new Failure(409, 'Select the active, unpaused game session.');
      }
      const player = livePlayer(await client.read('getPlayer'), body.pioneer);
      const id = locatorId(body.session, player.name);
      const read = async () => (await client.read('getMapMarkers')).find(row => row.ID === id);
      let label, location;
      if (action === 'place') {
        const groups = await Promise.all(locations.map(route => client.read(route)));
        const target = findDestination(groups, body, false);
        label = (target.item + ' · ' + target.building).replace(/[\p{C}]/gu, ' ').slice(0, 48);
        location = Object.fromEntries(['x', 'y', 'z'].map(k => [k, Math.round(target.location[k])]));
      }
      if (action !== 'status') {
        try { await write({ session: body.session, action, id, label, location }); }
        catch { throw new Failure(503, 'Game agent did not confirm the marker. Check the game is running and retry.'); }
      }
      const pin = await read();
      if ((action === 'place' && (!pin || pin.Name !== label || pin.CompassViewDistance !== 'CVD_Always' ||
            !validXYZ(pin.location) || ['x','y','z'].some(k => Math.abs(pin.location[k] - location[k]) > 1))) ||
          (action === 'remove' && pin)) {
        throw new Failure(502, 'The live map did not confirm the change. Retry the marker action.');
      }
      const message = pin ? 'Map + compass: ' + pin.Name + ' (' + ['x','y','z'].map(k => Math.round(pin.location[k] / 100)).join(', ') + ' m)' : 'No active locator marker';
      return { status: 200, ok: true, message };
    } finally { if (mutate) busy = false; }
  };
}

async function readBody(req) {
  const chunks = [];
  let length = 0;
  for await (const chunk of req.iterator({ destroyOnReturn: false })) {
    length += chunk.length;
    if (length > 4096) {
      req.resume();
      throw new Failure(413, 'Request too large.');
    }
    chunks.push(chunk);
  }
  try { return JSON.parse(Buffer.concat(chunks).toString('utf8')); }
  catch { throw new Failure(400, 'Invalid JSON.'); }
}

export function navigationServer(navigate, marker) {
  return createServer({ requestTimeout: 10000, headersTimeout: 10000 }, async (req, res) => {
    const reply = (status, ok, message) => {
      res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' });
      res.end(JSON.stringify({ ok, message }));
    };
    try {
      const stock = req.url === '/ping/stock';
      const markerAction = /^\/marker\/(place|remove|status)$/.exec(req.url)?.[1];
      if (!(markerAction && marker) && !stock && req.url !== '/ping') throw new Failure(404, 'Unknown endpoint.');
      if (!['localhost:3032', '127.0.0.1:3032'].includes(req.headers.host) || !origins.has(req.headers.origin)) {
        throw new Failure(403, 'Open the waypoint control in local Grafana.');
      }
      res.setHeader('Vary', 'Origin');
      res.setHeader('Access-Control-Allow-Origin', req.headers.origin);
      if (req.method === 'OPTIONS') {
        const headers = (req.headers['access-control-request-headers'] || '').toLowerCase().split(',').map(s => s.trim()).filter(Boolean);
        if (req.headers['access-control-request-method'] !== 'POST' || headers.some(h => h !== 'content-type')) {
          throw new Failure(403, 'Unsupported preflight.');
        }
        res.setHeader('Access-Control-Allow-Methods', 'POST');
        res.setHeader('Access-Control-Allow-Headers', 'Content-Type');
        if (req.headers['access-control-request-private-network'] === 'true') {
          res.setHeader('Access-Control-Allow-Private-Network', 'true');
        }
        return res.writeHead(204).end();
      }
      if (req.method !== 'POST') throw new Failure(405, 'Use POST.');
      if (!/^application\/json(?:\s*;\s*charset=utf-8)?$/i.test(req.headers['content-type'] || '')) {
        throw new Failure(415, 'Use application/json.');
      }
      const body = await readBody(req);
      const { status, ok, message } = markerAction ? await marker(body, markerAction) : await navigate(body, stock);
      reply(status, ok, message);
    } catch (error) {
      reply(error instanceof Failure ? error.status : 500, false,
        error instanceof Failure ? error.message : 'Waypoint service unavailable.');
    }
  });
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const { FRM_HOST: host, FRM_PORT: port } = process.env;
  if (!host || /fakeserver|[\s\/@?#]/i.test(host) || !/^\d+$/.test(port)) throw new Error('Configure a live FRM source.');
  const source = new URL('http://' + host + ':' + port);
  const token = async () => parseEnv(await readFile(process.env.FRM_CONFIG, 'utf8')).FRM_TOKEN?.trim();
  if (!await token()) throw new Error('Configure FRM write authentication.');
  const client = frmClient(source, token);
  navigationServer(navigator(client), locatorMarkers(client)).listen(3032, '127.0.0.1', () =>
    console.log('Waypoint service listening on http://localhost:3032/ping'));
}
