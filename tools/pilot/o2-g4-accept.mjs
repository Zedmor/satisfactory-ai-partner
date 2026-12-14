// Reconcile the installed G4 equipment, crude and fuel joints and external cables.
import fs from 'node:fs';
import {basename} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import {parseSave,leaf,cls,owner} from '../planner/savelib.mjs';
import * as K from '../planner/bp-kit.mjs';
const root=new URL('../planner/runs/o2/commission/design/',import.meta.url);
const read=k=>JSON.parse(fs.readFileSync(new URL(k+'.json',root)));
const file=process.argv[2],digest=()=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const hash=digest(),s=parseSave(file);
assert.equal(s.header.sessionName,'test');
const actors=new Map(s.objs.filter(o=>o.transform).map(o=>[leaf(o.instanceName),o]));
const actor=id=>{assert(actors.has(id),id);return actors.get(id)};
const meters=t=>['x','y','z'].map(k=>t[k]/100);
const near=(a,b)=>assert(K.len(K.sub(a,b))<.002,JSON.stringify([a,b]));
const total={},add=cost=>{for(const [key,n]of Object.entries(cost))total[key]=(total[key]||0)+n};
const layout=read('layout');
const stamps=[];
for(const m of [layout]){
 const r=read('placed-'+m.name);
 assert.equal(actor(r.proxy).properties.mBlueprintName.value.value,m.name);
 assert.deepEqual(r.pose,[...m.origin,0]);
 assert.deepEqual(r.charged,m.cost);
 add(r.charged);
 const base=new URL(m.name,root).pathname;
 const bp=K.loadBlueprint(base+'.sbp',base+'.sbpcfg');
 const parts=bp.objects.filter(t=>t.transform);
 const installed=[...actors.values()].filter(t=>leaf(t.properties.mBlueprintProxy?.value?.pathName)===r.proxy);
 assert.equal(parts.length,installed.length);
 for(const part of parts){
  const match=installed.find(o=>cls(o)===K.short(part.typePath));
  assert(match);
  if(cls(match)!=='Build_PowerLine_C')near(K.mul(K.tr(match),.01),K.add(m.origin,K.mul(K.tr(part),.01)));
 }
 stamps.push({name:m.name,proxy:r.proxy,parts:installed.map(o=>leaf(o.instanceName))});
}
const crude=read('../connected-dry').slice(0,10);
assert.equal(crude[8].name,'Build_Pipeline_C_2147056547');
const fuel=read('fuel-joint');
add(fuel.charged);
for(const chain of [crude,fuel.rows]){
 for(const [i,row]of chain.entries()){
  const o=actor(row.name);
  near(K.mul(K.tr(o),.01),meters(row.loc));
  if(i===0)continue;
  const prev=chain[i-1];
  const [port]=Object.entries(row.ports).find(([,v])=>v.peer===prev.name);
  const [remote]=Object.entries(prev.ports).find(([,v])=>v.peer===row.name);
  const here=o.instanceName+'.'+port,there=actor(prev.name).instanceName+'.'+remote;
  for(const [a,b] of [[here,there],[there,here]])assert.equal(s.byName.get(a).properties.mConnectedComponent.value.pathName,b);
 }
}
// A saved port ID alone cannot establish whether a pipe belongs to a network.
const nets=s.objs.filter(o=>cls(o)==='FGPipeNetwork');
const membership=chain=>chain.filter(row=>row.name.startsWith('Build_Pipeline_C_')).map(row=>{
 const a=actor(row.name);
 const registered=nets.filter(n=>n.properties.mFluidIntegrantScriptInterfaces?.values.some(t=>t.pathName===a.instanceName));
 assert.equal(registered.length,1,row.name);
 const network=registered[0].properties.mPipeNetworkID?.value??0;
 const ports=[0,1].map(i=>s.byName.get(a.instanceName+'.PipelineConnection'+i).properties.mPipeNetworkID?.value??0);
 return {name:row.name,network,ports};
});
const oil=membership(crude),product=membership(fuel.rows);
assert.equal(new Set(oil.map(o=>o.network)).size,1);
assert.notEqual(oil[0].network,product[0].network);
const discrepancies=[...oil,...product].filter(r=>r.ports.some(k=>k!==r.network));
const installed={};
for(const key of ['starter','pump-mast','b1-west','b1-east']){
 const r=read(key);
 near(K.mul(K.tr(actor(r.receipt.actor)),.01),meters(r.receipt.position_cm));
 installed[key]=meters(r.receipt.position_cm);
 add(r.charged);
}
const cables=[...actors.values()].filter(o=>cls(o)==='Build_PowerLine_C').map(o=>({
 name:leaf(o.instanceName),ends:['source','target'].map(k=>leaf(owner(o.specialProperties[k].pathName)))
}));
const links=[];
const switched=fs.existsSync(new URL('battery-feed.json',root));
for(const key of ['intake-cable','pump-feeder','process-feeder','west-cable','south-cable',switched?'battery-feed':'charge-lead']){
 const r=read(key);
 const pair=cables.filter(c=>c.ends.includes(r.src)&&c.ends.includes(r.dst));
 assert.equal(pair.length,1,key);
 add(r.charged);
 links.push({key,actor:pair[0].name,points:r.sockets.map(meters)});
}
const gen=fuel.rows[0].name,net=new Set([gen]);
for(const id of net)for(const {ends}of cables)if(ends.includes(id))for(const a of ends)net.add(a);
assert.equal(net.size,switched?16:15);
assert(!net.has(read('charge-lead').src));
if(switched){
 const removed=read('charge-removed');
 assert(!actors.has(removed.actor));
 add(read('charge-lead').charged);
 add({Desc_Cable_C:-removed.refund});
}
assert.equal(net.has(read('starter').receipt.actor),switched);
assert(net.has(crude[0].name)&&[...net].filter(id=>id.startsWith('Build_OilRefinery_C')).length===5);
assert.equal(hash,digest());
const report={save:basename(file),hash,stamps,installed,links,total,switched,discrepancies,net:[...net],crudeJoints:9,fuelJoints:2};
console.log(report.save,discrepancies,report.links.map(v=>v.actor),total);
if(process.argv.includes('--ramp')){
 const full=read('full'),lend=read('g4-lend');
 assert(switched && full.time>lend.time && fs.statSync(file).mtimeMs>1000*full.time);
 assert.equal(lend.result.moved,1);
 assert.deepEqual(lend.before.shards,[1,0]);
 const speeds=[1,1,1,1,1,2/3,4/3];
 const ids=[2147372114,2147191968,2147191967,2147191943,2147191942,2147191941,2146591345];
 assert.equal(full.units.length,ids.length);
 const measured=full.units.map((u,i)=>{
  assert.equal(u.name.split('_').at(-1),String(ids[i]));
  const m=actor(u.name);
  assert(net.has(u.name));
  for(const key of ['mCurrentPotential','mPendingPotential']){
   const clock=m.properties[key]?.value??1;
   assert(Math.abs(clock-speeds[i])<.0001,key+' on '+u.name+' = '+clock);
  }
  return [u.name,u.after];
 });
 const miner=actor('Build_MinerMk2_C_2146683513');
 for(const key of ['mCurrentPotential','mPendingPotential'])assert.equal(miner.properties[key]?.value??1,1);
 function shards(machine){
  const inv=s.byName.get(machine.properties.mInventoryPotential.value.pathName);
  assert(inv&&inv.instanceName.startsWith(machine.instanceName+'.'));
  return (inv.properties.mInventoryStacks?.values??[]).reduce((n,stack)=>{
   const item=stack.properties.Item.value.itemReference.pathName;
   return n+(item.endsWith('.Desc_CrystalShard_C')?stack.properties.NumItems.value:0);
  },0);
 }
 assert.equal(shards(actor(gen)),1);
 assert.equal(shards(miner),0);
 report.ramp={measured,shards:[0,1],movedFrom:leaf(miner.instanceName)};
 console.log('Verified full clocks and G4 shard');
}
if(process.argv.includes('--issue'))fs.writeFileSync(new URL('as-built.json',root),JSON.stringify(report,null,2)+'\n');
