import { randomUUID, createHash } from 'node:crypto';
import { mkdir, readFile, rename, rmdir, stat, unlink, writeFile } from 'node:fs/promises';
import { join } from 'node:path';
import { setTimeout as wait } from 'node:timers/promises';

export function locatorId(session, name) {
  const hash = createHash('sha256').update(JSON.stringify([session, name])).digest();
  const words = [0, 4, 8].map(i => (hash.readUInt32BE(i) & 0x7fffffff).toString(16).padStart(8, '0'));
  return ('29445A4A' + words.join('')).toUpperCase();
}

// Share the game agent's exclusive publication lock with its other controllers.
// Await the individual receipt outside the lock. The game executes each request on its main thread.
export async function gameMarker(params, root = process.env.AGENT_MAILBOX) {
  const clientId = randomUUID(), requestId = randomUUID();
  const lock = join(root, '.controller.lock'), owner = join(lock, 'owner.json');
  const slot = join(root, 'requests', 'request.json'), temp = join(root, 'requests', requestId + '.tmp');
  const response = join(root, 'responses', requestId + '.json');
  await mkdir(lock);
  try {
    await writeFile(owner, JSON.stringify({ clientId, host: 'waypoint', pid: process.pid }));
    const occupied = await stat(slot).catch(e => { if (e.code !== 'ENOENT') throw e; });
    if (occupied) throw new Error('Controller busy');
    await writeFile(temp, JSON.stringify({ protocolVersion: 1, clientId, requestId, method: 'locatorMarker',
      params: { ...params, expires: Math.floor(Date.now() / 1000) + 6 } }), { flag: 'wx' });
    await rename(temp, slot);
  } finally {
    await unlink(temp).catch(e => { if (e.code !== 'ENOENT') throw e; });
    await unlink(owner).catch(e => { if (e.code !== 'ENOENT') throw e; });
    await rmdir(lock);
  }
  const until = Date.now() + 7000;
  do {
    const raw = await readFile(response, 'utf8').catch(e => { if (e.code !== 'ENOENT') throw e; });
    if (raw) {
      const result = JSON.parse(raw);
      await unlink(response);
      if (result.requestId !== requestId || !result.ok || result.result?.id !== params.id) {
        console.warn('Locator marker rejected:', result.error?.message ?? 'unconfirmed receipt');
        throw new Error('Game did not confirm the marker');
      }
      return;
    }
    await wait(80);
  } while (Date.now() < until);
  throw new Error('Game agent timeout');
}
