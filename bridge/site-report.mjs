// Local operator only. Generate a report preview first, then send the reviewed JPEG and caption.
import {REST,Routes} from 'discord.js';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {jobCard} from './job-visual.mjs';
const [mode,path]=process.argv.slice(2);
const guild=process.env.DISCORD_GUILD_ID,channel=process.env.DISCORD_CHANNEL_ID;
const def=JSON.parse(await readFile(path,'utf8'));
assert(/^[a-z0-9-]{3,54}$/.test(def.id)&&def.title?.length<128&&def.text?.length<3500&&def.panels?.length===2);
// Only a local, reviewed report may opt in to the public digest.
let showcase;
if(def.publicJob){
 const jobs=JSON.parse(await readFile(new URL('../tools/showcase/jobs.json',import.meta.url)));
 assert(Object.hasOwn(jobs,def.publicJob),'Unreviewed public job');
 const text=def.text.split(/\n\n\[/)[0].replaceAll('**','').trim();
 const pair=JSON.stringify([def.title,text]);
 assert(!/https?:|localhost|@|\/home\/|\/mnt\/|\.sav\b|\d{17,20}/i.test(pair),'Remove local or identifying text');
 showcase=[def.publicJob,createHash('sha256').update(pair).digest('hex')];
}
const jpg=path+'.jpg';
if(mode==='preview'){
 await writeFile(jpg,await jobCard(def));console.log(jpg);
}else{
 assert.equal(mode,'publish');
 const data=await readFile(jpg);
 assert(data.length<8e6&&data.readUInt16BE()===0xffd8);
 const root=new URL('./.report-state/',import.meta.url);
 await mkdir(root,{recursive:true});
 const receipt=new URL(def.id+'.json',root);
 const client=new REST({version:'10'}).setToken(process.env.DISCORD_BOT_TOKEN);
 const me=await client.get(Routes.user('@me'));
 assert(me.bot && /^\d{17,20}$/.test(guild) && /^\d{17,20}$/.test(channel));
 assert.equal((await client.get(Routes.channel(channel))).guild_id,guild);
 const tag='Foreman · '+def.id;
 const prior=await readFile(receipt,'utf8').then(JSON.parse).catch(e=>{if(e.code!=='ENOENT')throw e});
 const name=def.id+'.jpg';
 let sent=prior??(await client.get(Routes.channelMessages(channel),{query:new URLSearchParams({limit:50})}))
   .find(m=>m.author.id===me.id&&m.embeds.some(e=>e.footer?.text===tag));
 if(!sent)sent=await client.post(Routes.channelMessages(channel),{
  body:{nonce:createHash('sha256').update(tag).digest('hex').slice(0,22),enforce_nonce:true,allowed_mentions:{parse:[]},
    embeds:[{title:def.title,description:def.text,image:{url:'attachment://'+name},color:def.good===false?0xd89132:0x35ab92,footer:{text:tag},timestamp:new Date().toISOString()}],
    attachments:[{id:0,filename:name,description:def.panels.map(p=>p[0]).join(' • ')}]},
  files:[{name,data}]});
 const m=await client.get(Routes.channelMessage(channel,sent.id));
 assert(m.author.id===me.id&&m.embeds.some(e=>e.footer?.text===tag&&e.image?.url?.includes(name)));
 await writeFile(receipt,JSON.stringify({id:m.id,channel,showcase}),{mode:0o600});
 console.log('https://discord.com/channels/'+join(guild,channel,m.id),m.embeds[0].image.width,m.embeds[0].image.height);
}
