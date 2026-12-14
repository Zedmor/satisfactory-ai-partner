import test from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { once } from 'node:events';
import { createChatPoll } from './game.mjs';

test('polls FRM history and posts each authorized new command once', async t => {
  const id = '01234567-89ab-cdef-0123-456789abcdef';
  const first = { Type: 'Player', Sender: 'Ada', ServerTimeStamp: 1, Message: '@foreman design' };
  const history = [first];
  const posts = [];
  const calls = [];
  const server = createServer(async (req, res) => {
    if (req.url === '/getChatMessages' && req.method === 'GET') return res.end(JSON.stringify(history));
    let body = '';
    for await (const chunk of req) body += chunk;
    posts.push([req.method, req.url, req.headers['x-frm-authorization'], JSON.parse(body)]);
    res.end(JSON.stringify([{IsSent: true}]));
  });
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  t.after(() => { server.closeAllConnections(); server.close(); });
  const poll = createChatPoll({
    base: 'http://127.0.0.1:' + server.address().port, player: 'Ada', token: 'mock',
  }, {
    async requestDesign(...args) {
      calls.push(args);
      if (args[1]?.target === 'Unknown Part') throw new Error('internal validation detail');
      return 'queued';
    },
    async designStatus(uuid) { calls.push(uuid); return 'running'; },
  });
  await poll();
  history.push(...[
    { Sender: 'guest' }, { Type: 'System' }, { Message: '@foreman status bad' },
    { Message: '@foreman design other' }, {}, { Message: '@foreman status ' + id },
    { Message: '@foreman design Heavy Modular Frame at 2.5/min' },
    { Message: '@foreman design Unknown Part at 1/min' },
    { Message: '@foreman design Rotor at many/min' },
  ].map(fields => ({ ...first, ServerTimeStamp: 2, ...fields })));
  await poll();
  await poll();
  assert.deepEqual(calls, [
    ['game'], id, ['game', { target: 'Heavy Modular Frame', rate: 2.5 }],
    ['game', { target: 'Unknown Part', rate: 1 }],
  ]);
  assert.deepEqual(posts, ['queued', 'running', 'queued', 'The designer could not complete this request.'].map(message =>
    ['POST', '/sendChatMessage', 'mock', { sender: 'Foreman', message }]));
});
