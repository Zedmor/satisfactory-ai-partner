// Fetch only illustrated site reports for this operator, never a channel transcript.
import { REST, Routes } from '../../bridge/node_modules/discord.js/src/index.js';
import { readFile } from 'node:fs/promises';
import { createHash } from 'node:crypto';
import { setTimeout as sleep } from 'node:timers/promises';
const { DISCORD_CHANNEL_ID: channel, DISCORD_GUILD_ID: guild, DISCORD_BOT_TOKEN } = process.env;
const api = new REST({version:'10'}).setToken(DISCORD_BOT_TOKEN);
const me = await api.get(Routes.user('@me'));
if (!me.bot || !guild || (await api.get(Routes.channel(channel))).guild_id !== guild) throw Error('Destination mismatch');
for (const key of process.argv.slice(2)) {
  if (!/^[a-z0-9-]{3,54}$/.test(key)) throw Error('Invalid report key');
  const receipt = JSON.parse(await readFile(new URL('../../bridge/.report-state/'+key+'.json', import.meta.url)));
  if (receipt.channel !== channel) throw Error('Wrong receipt');
  const post = await api.get(Routes.channelMessage(channel, receipt.id));
  const card = post.embeds.find(e=>e.footer?.text === 'Foreman · '+key);
  if (post.author.id !== me.id || post.webhook_id || !card?.image || !card.title) throw Error('Unverified site report');
  const text = card.description.split(/\n\n\[/)[0].replaceAll('**','').trim();
  const digest = createHash('sha256').update(JSON.stringify([card.title,text])).digest('hex');
  console.log(JSON.stringify({key, digest, title:card.title, text, at:Date.parse(post.timestamp)/1000}));
  await sleep(200);
}
