// Read-only belt survey. Run against an autosave of the live session, with
// the installed warehouse.json as argument two. No register or save writes.
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {parseSave, tagBuildings, cls, owner, val, posM, leaf} from '../planner/savelib.mjs';

const [file,policy]=process.argv.slice(2);
const plan=JSON.parse(fs.readFileSync(policy));
const ctx=parseSave(file), tags=tagBuildings(ctx,{write:false});
const read=async name=>{
 const res=await fetch('http://127.0.0.1:8080/get'+name,{redirect:'error',signal:AbortSignal.timeout(12000)});
 assert(res.ok,name);
 return res.json();
};
const session=await read('SessionInfo');
assert.equal(session.SessionName,'test');
assert.equal(plan.session,session.SessionName);
assert.equal(ctx.header.sessionName,plan.session);
const nodes=new Map(), edges=new Map(), links=new Map();
for(const o of ctx.objs){
 const id=leaf(o.instanceName);
 if(o.transform&&cls(o).startsWith('Build_')){
  const rules={};
  for(const r of val(o,'mSortRules',[])){
   const key='Output'+((r.properties.OutputIndex?.value??0)+1);
   assert(!rules[key],'Multiple rules on '+key);
   rules[key]=leaf(r.properties.ItemClass.value.pathName);
  }
  nodes.set(id,{tag:tags.get(o.instanceName)||id,xyz:posM(o).map(Math.round).join(', '),rules});
 }
 if(cls(o)!=='FGFactoryConnectionComponent')continue;
 const other=val(o,'mConnectedComponent')?.pathName;
 if(!other)continue;
 assert.equal(val(ctx.byName.get(other),'mConnectedComponent')?.pathName,o.instanceName);
 const src=leaf(owner(o.instanceName)),dst=leaf(owner(other));
 links.set(src+'.'+id,dst);
 if(id.startsWith('Output')||id==='ConveyorAny1'){
  assert(/^(Input\d+|ConveyorAny0)$/.test(leaf(other)));
  if(!edges.has(src))edges.set(src,[]);
  edges.get(src).push([dst,id]);
 }
}
const moving=[...await read('Belts'),...await read('Lifts')];
assert.equal(moving.length,[...nodes.keys()].filter(k=>/^Build_Conveyor(Belt|Lift)/.test(k)).length);
for(const r of moving){
 assert(nodes.has(r.ID));
 for(const i of [0,1])assert.equal(links.get(r.ID+'.ConveyorAny'+i)??'',r['ConnectedTo'+i],r.ID);
}
const stats=await read('ProdStats');
const names=new Map(stats.map(t=>[t.ClassName,t.Name]));
const solids=new Set(stats.filter(t=>t.Type==='Solid').map(t=>t.ClassName));
const special={Desc_Wildcard_C:'Any',Desc_Overflow_C:'Overflow',Desc_None_C:'None'};
const switches=await read('SplitterMerger');
for(const gate of switches){
 const {rules}=nodes.get(gate.ID);
 for(const [k,v] of Object.entries(rules)){
  const side=['Center','Right','Left'][Number(k.slice(-1))-1];
  assert.deepEqual(gate.Splitter[side],[special[v]||names.get(v)],gate.ID);
 }
}
const tag=id=>nodes.get(id).tag;
function destinations(start,code,through=false){
 const todo=[[start,[]]],seen=new Set(),found=[];
 while(todo.length){
  const [id,via]=todo.shift();
  if(seen.has(id))continue;
  seen.add(id);
  if(id!==start&&!id.startsWith('Build_Conveyor')){
   found.push({id,via});
   if(!through||!id.startsWith('Build_StorageContainer'))continue;
  }
  for(const [dst,key] of edges.get(id)||[]){
   const rule=nodes.get(id).rules[key];
   if(rule==='Desc_None_C'||(code&&rule&&!special[rule]&&code!==rule))continue;
   todo.push([dst,rule==='Desc_Overflow_C'?[...via,tag(id)]:via]);
  }
 }
 return found;
}
const feeds=new Map(plan.lines.flatMap(l=>[l.source,...(l.alternates||[])].map(id=>[id,l])));
const bins=await read('StorageInv'), units=[...await read('Factory'),...await read('Extractor')];
const sinks=[...nodes.keys()].filter(k=>k.startsWith('Build_ResourceSink_C'));
const assets={},sources=[],inputs=new Map(),disposal=[];
const central=destinations(plan.arrival,null,true).filter(d=>sinks.includes(d.id)).map(d=>d.id);
const returns=new Set(plan.relief&&plan.enabled?['2146730507','2146722842','2146725583'].map(n=>'Build_StorageContainerMk1_C_'+n):[]);
const floors=plan.surplus?{2146992736:7500,2147170317:7500,2146423505:400,2146501830:500,
 2146365857:3000,2147057848:1000,2143720648:1000,2146985271:150,2146966135:150,2147195874:1400,
 2147456999:700,2144276355:1200,2147387813:1600,2147224626:1000}:{};

for(const row of [...units,...bins]){
 const id=row.ID;
 const list=destinations(id);
 const feed=feeds.get(id);
 const {xyz}=nodes.get(id);
 assets[id]={tag:tag(id),xyz,to:list.map(d=>tag(d.id)).join(', '),pickup:feed?.item,reserve:floors[id.split("_").at(-1)]??feed?.reserve,returnDock:returns.has(id)};
 for(const d of list){
  if(!inputs.has(d.id))inputs.set(d.id,[]);
  inputs.get(d.id).push(tag(id));
 }
 for(const p of row.production||[]){
  assert(names.has(p.ClassName),p.ClassName);
  const solid=solids.has(p.ClassName);
  const path=solid?destinations(id,p.ClassName,true):[];
  const waste=path.filter(d=>sinks.includes(d.id));
  for(const d of waste)disposal.push({sink:tag(d.id),xyz:nodes.get(d.id).xyz,source:tag(id),item:p.Name,via:d.via.join(' → ')||'Direct'});
  const transfer=path.find(d=>returns.has(d.id));
  if(transfer){
   for(const k of central)disposal.push({sink:tag(k),xyz:nodes.get(k).xyz,source:tag(id),item:p.Name,via:tag(transfer.id)+' → HM-1'});
  }
  sources.push({id,code:p.ClassName,solid,transfer:transfer&&tag(transfer.id),waste:waste.map(d=>tag(d.id)).join(', '),belt:path.some(d=>d.id===plan.arrival)});
 }
}
for(const [id,asset] of Object.entries(assets))asset.from=(inputs.get(id)||[]).join(', ');
for(const id of sinks)if(!disposal.some(d=>d.sink===tag(id)))disposal.push({sink:tag(id),xyz:nodes.get(id).xyz,via:'Check source'});
const end=await read('SessionInfo');
assert.equal(end.SessionName,plan.session);
assert(end.TotalPlayDuration>=session.TotalPlayDuration);
console.log(JSON.stringify({surveyed:new Date().toISOString(),session:plan.session,segmentCount:moving.length,enabled:plan.enabled,assets,sources,disposal,
 centralSinks:central.map(tag)},null,1));
