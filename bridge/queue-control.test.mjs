import {test} from 'node:test';
import assert from 'node:assert/strict';
import {controls,permitted,parse} from './queue-control.mjs';
import {execFileSync} from 'node:child_process';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {fileURLToPath} from 'node:url';

test('operator, channel and guild required on every button and slash command',()=>{
 const ctx={user:{id:'abc'},channelId:'c',guildId:'g'};
 const allow=over=>permitted({...ctx,...over},'abc','g','c');
 assert(allow({}));
 for(const x of [{user:{id:'x'}},{channelId:'x'},{guildId:null},{user:{id:'abc',bot:true}}])assert(!allow(x));
});
test('only exact directives run directly',()=>{
 for(const t of ['why pause?','do not pause','resume?','queue next steps','show me how to run','pause; ls'])assert.equal(parse(t),null);
 assert.equal(parse('Please pause the queue.')[0].action,'pause');
 assert.equal(parse('run next job')[0].action,'run');
});
test('isolated real SQLite worker updates and applies only a reviewed schedule',async t=>{
 const tmp=mkdtempSync(join(tmpdir(),'queue-test-'));
 t.after(()=>rmSync(tmp,{recursive:true,force:true}));
 const run=async (...args)=>execFileSync(fileURLToPath(new URL('../scripts/factory-jobs',import.meta.url)),args,
  {env:{...process.env,FOREMAN_STATE:tmp},encoding:'utf8',stdio:['ignore','pipe','pipe']});
 const board=async()=>JSON.parse(await run('board'));
 let now=0;
 const c=controls(run,()=>now);
 await c.apply(parse('pause queue'));
 assert((await board()).paused);
 assert.match(await c.apply(parse('run next job')),/paused/);
 await c.apply(parse('resume'));
 assert(!(await board()).paused);
 const rows=[...parse('add check-west 12 Check west aisle'),...parse('rate w1-test 25 4.5 Automated Wiring'),...parse('stock steel-check 80 10 Steel Pipe')];
 const preview=await c.preview(rows,'channel');
 const id=preview.components[0].components[0].custom_id;
 assert.equal((await board()).jobs.length,0);
 assert.match(await c.confirm(id,'private'),/expired/);
 assert.match(await c.confirm(id,'channel'),/Queue updated/);
 assert.equal((await board()).jobs.length,3);
 assert.match(await c.confirm(id,'channel'),/expired/);
 const upd=parse('priority w1-test 7');
 const stale=await c.preview(upd,'private');
 await c.apply(parse('priority w1-test 15'));
 assert.match(await c.confirm(stale.components[0].components[0].custom_id,'private'),/changed/);
 await c.apply(upd);
 assert.equal((await board()).jobs[0].rank,7);
 const expiry=await c.preview(upd,'private');
 now+=301000;
 assert.match(await c.confirm(expiry.components[0].components[0].custom_id,'private'),/expired/);
 await assert.rejects(run('schedule',JSON.stringify([{...rows[0],id:'new-job'},rows[1]])));
 assert.equal((await board()).jobs.length,3);
 for(const action of ['arm','remote-stamp','verify','cancel','resolve','build','tick','shell']){
   await assert.rejects(c.preview([{...rows[0],id:'new-job',action}],'private'));
 }
});
test('placement requires explicit coordinates and a single-use button',async()=>{
 const calls=[];
 const c=controls(async(cmd,body)=>{
   if(cmd==='board')return '{"jobs":[]}';
   assert.equal(cmd,'remote-stamp');
   calls.push(JSON.parse(body));
   return calls.length===1?'{"fingerprint":"sha","cost":{"Desc_Cable_C":8},"session":"test"}':'{"armed":"access"}';
 });
 const rows=parse('build access HUB-Access 123 -40 148 90');
 await assert.rejects(c.preview(rows,'channel'));
 const p=await c.preview(rows,'channel',true);
 assert.match(p.content,/Cable × 8/);
 assert.equal(calls[0].confirm,undefined);
 await c.confirm(p.components[0].components[0].custom_id,'channel');
 assert.equal(calls[1].confirm,'sha');
 assert.deepEqual(calls[0].pose,[123,-40,148,90]);
});
