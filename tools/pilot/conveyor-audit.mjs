// Replay saved conveyor contents against live recipes. No game inputs.
// Follow only known conveyor outputs and simple junctions. Ignore storage,
// smart routing, unknown consumers and loops, which need a separate review.
import {parseSave,leaf,val} from '../planner/savelib.mjs';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {pathToFileURL} from 'node:url';

export function audit(world, machines) {
  const units = new Map(machines.filter(m=>m.IsConfigured && m.ingredients.length).map(m=>[m.ID,m]));
  const targets=new Map(), pos=new Map();
  for(const o of world.objs){
    const actor=leaf(o.instanceName);
    if(o.transform && actor.startsWith('Build_')){
      const p=o.transform.translation;
      pos.set(actor,[p.x,p.y,p.z].map(n=>Math.round(n)/100));
    }
    const other=val(o,'mConnectedComponent')?.pathName;
    if(!other)continue;
    const [a,k]=o.instanceName.split('.').slice(-2);
    const [b,j]=other.split('.').slice(-2);
    if(!/^(Output\d+|ConveyorAny1)$/.test(k)||!/^(Input\d+|ConveyorAny0)$/.test(j))continue;
    if(!targets.has(a))targets.set(a,new Set());
    targets.get(a).add(b);
  }
  function downstream(a,seen=new Set()) {
    if(units.has(a))return [a];
    if(seen.size>=120 || seen.has(a) || !targets.has(a))return null;
    if(!/^Build_Conveyor(BeltMk\d|LiftMk\d|AttachmentSplitter|AttachmentMerger)_C_/.test(a))return null;
    const hops=[];
    for(const b of targets.get(a)){
      const child=downstream(b,new Set(seen).add(a));
      if(!child)return null;
      hops.push(...child);
    }
    return [...new Set(hops)];
  }
  const conflicts=[];
  let checked=0,other=0,wrong=0;
  for(const o of world.objs) {
    const s=o.specialProperties;
    if(!s?.beltsInChain || !s.items?.length)continue;
    const end=leaf(s.lastBelt.pathName);
    const consumers=downstream(end);
    if(!consumers?.length){other++;continue;}
    checked++;
    const accepts=new Set(consumers.flatMap(k=>units.get(k).ingredients.map(v=>v.ClassName)));
    const bad={};
    for(const item of s.items){
      const code=leaf(item.item.itemReference.pathName);
      if(!accepts.has(code)){bad[code]=(bad[code]||0)+1;wrong++;}
    }
    if(!Object.keys(bad).length)continue;
    const first=s.items.reduce((best,v)=>best.position>v.position?best:v);
    conflicts.push({end,chain:leaf(o.instanceName),wrong:bad,head:leaf(first.item.itemReference.pathName),
      consumers:consumers.map(k=>({id:k,recipe:units.get(k).Recipe,position:pos.get(k)}))});
  }
  return {checked,skippedNonempty:other,wrong,conflicts};
}

if(process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href){
  const world=parseSave(process.argv[2]);
  const get=async k=>{
    const response=await fetch('http://localhost:8080/get'+k,{signal:AbortSignal.timeout(12000)});
    assert(response.ok);
    return response.json();
  };
  const session=await get('SessionInfo');
  assert.equal(world.header.sessionName, 'test');
  assert.equal(session.SessionName,world.header.sessionName);
  const result={sampled:new Date().toISOString(),play:session.TotalPlayDuration,...audit(world,await get('Factory'))};
  if(process.argv[3])fs.writeFileSync(process.argv[3],JSON.stringify(result,null,2)+'\n');
  console.log(result.checked,'nonempty chains checked,',result.skippedNonempty,'outside scope,',result.wrong,'incompatible items');
  for(const c of result.conflicts)console.log(c.chain,c.wrong,'→',c.consumers.map(v=>v.recipe).join(', '));
}
