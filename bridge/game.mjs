import { pathToFileURL } from 'node:url';
import { setTimeout as delay } from 'node:timers/promises';

const customDesignCommand = /^@foreman design +(.+?) +at +([+-]?(?:\d+(?:\.\d+)?|\.\d+))\/min$/;
const statusCommand = /^@foreman status ([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})$/i;

export function createChatPoll({ base, player, token }, { requestDesign, designStatus }) {
  if (!player?.trim() || !token?.trim()) throw new Error('Set FRM_PLAYER and FRM_TOKEN');
  const url = new URL(base);
  if (!['http:', 'https:'].includes(url.protocol)) throw new Error('Invalid FRM_URL');
  const seen = new Set();
  let initialized = false;

  async function request(path, options) {
    const response = await fetch(new URL(path, url), {
      redirect: 'error', signal: AbortSignal.timeout(5000), ...options,
    });
    if (!response.ok) throw new Error('FRM returned HTTP ' + response.status);
    return response;
  }

  return async function poll() {
    const rows = await (await request('/getChatMessages')).json();
    if (!Array.isArray(rows)) throw new Error('Invalid FRM chat history');
    for (const row of rows) {
      if (row?.Type !== 'Player' || row.Sender !== player || typeof row.Message !== 'string') continue;
      const command = row.Message.trim();
      const status = statusCommand.exec(command);
      const custom = customDesignCommand.exec(command);
      if (command !== '@foreman design' && !custom && !status) continue;
      const key = JSON.stringify([row.ServerTimeStamp, row.TimeStamp, row.Message]);
      if (seen.has(key)) continue;
      seen.add(key);
      if (!initialized) continue;

      let message;
      try {
        if (custom) {
          const [, target, rate] = custom;
          message = await requestDesign('game', { target: target.trim(), rate: Number(rate) });
        } else {
          message = status ? await designStatus(status[1]) : await requestDesign('game');
        }
      } catch {
        message = 'The designer could not complete this request.';
      }
      const response = await request('/sendChatMessage', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-FRM-Authorization': token },
        body: JSON.stringify({ sender: 'Foreman', message }),
      });
      const reply = await response.json();
      const receipt = Array.isArray(reply) ? reply[0] : reply;
      if (receipt?.IsSent !== true) throw new Error('FRM declined the chat reply');
    }
    initialized = true;
  };
}

if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url) {
  const { FRM_URL: base, FRM_PLAYER: player, FRM_TOKEN: token } = process.env;
  if (!base || !player || !token) throw new Error('Set FRM_URL, FRM_PLAYER and FRM_TOKEN');
  const { requestDesign, designStatus } = await import('./designer.mjs');
  const poll = createChatPoll({ base, player, token }, { requestDesign, designStatus });
  for (;;) {
    try {
      await poll();
    } catch (error) {
      console.error('Chat poll failed:', error.message);
    }
    await delay(2000);
  }
}
