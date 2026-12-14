// Split the priced assembly into a high deck and two independent bents.
// Keep the shrine and nest in an open strip between the two support groups.
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
const root=fileURLToPath(new URL('../planner/runs/c7-cubes/',import.meta.url));
const m=JSON.parse(fs.readFileSync(root+'commission/works.json'));
const source=K.loadBlueprint(root+m.bp+'.sbp',root+m.bp+'.sbpcfg');
const lib=conveyorKit(root,[0,0,0],[0,0,0],0,1984000000).lib;
const cls=o=>K.short(o.typePath),gd=loadGameData().gameData;
const parts=source.objects.filter(o=>o.transform);
const offset=parts.findIndex(o=>cls(o)==='Build_PillarBase_C');
assert(offset>0);
const sections=['West-R4','East-R3','Hall-R4'];
const origins=[[1398,96,128],[1440,96,128],[1416,96,168]];
const dims=[[4,4,12],[3,4,12],[7,4,5]];
const zone=new Map(),total={};
for(const [i,o]of parts.entries()){
 const code=cls(o),pt=K.add(m.modelOrigin,K.mul(K.tr(o),.01));
 const pad=m.pads[i-offset],member=m.members[i-offset-m.pads.length];
 if(pad||member){
  assert.equal(code,pad?'Build_PillarBase_C':'Build_Beam_C');
  assert(K.len(K.sub(pt,pad?pad.center:member.p))<.001);
 }
 const key=pad||member&&!['girder','truss'].includes(member.role)?(pt[0]<1416?0:1):2;
 if(member&&key!==2)assert((member.q[0]<1416)===(key===0));
 zone.set(o.instanceName,{key,pad,member});
}
for(const [k,label]of sections.entries()){
 const origin=origins[k],name='HUB-P1-C7-'+label;
 const selected=o=>zone.get(o.parentEntityName||o.instanceName)?.key===k;
 const objects=K.jclone(source.objects.filter(selected));
 const v=([x,y,z])=>({x,y,z});
 const delta=K.mul(K.sub(m.modelOrigin,origin),100);
 for(const o of objects.filter(o=>o.transform)){
  o.transform.translation=v(K.add(K.tr(o),delta));
  if(cls(o)==='Build_PowerLine_C')for(const x of o.properties.mWireInstances.values[0].properties.Locations){
   x.value=v(K.add([x.value.x,x.value.y,x.value.z],delta));
  }
 }
 const bp=K.makeBlueprint(source,name,objects,dims[k],'C7 · '+label+' · Install west and east supports before the cube hall.');
 bp.header.itemCosts=stampCost(objects,gd.buildings,{loaded:[...lib.loaded,'8371','11161','11708'],bps:lib.bps});
 K.fixStructSizes(bp.objects,bp.header.saveVersion);
 const path='production/F-C7/issue/',w=K.writeBlueprint(bp,root+path,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
 const check=K.checkReferences(copy.objects);
 assert.deepEqual(check.errors,[]);
 assert.equal(check.stats.conveyorLinks,k===2?36:0);
 assert.equal(check.stats.wires,k===2?10:0);
 const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
 for(const [code,n]of Object.entries(cost))total[code]=(total[code]||0)+n;
 const group=[...zone.values()].filter(v=>v.key===k);
 const roots=copy.objects.filter(o=>o.transform).map(o=>({kind:cls(o),xyz:K.add(origin,K.mul(K.tr(o),.01))}));
 const data={name,origin:K.add(origin,[[0,0,0],[-1,0,0],[0,0,0]][k]),modelOrigin:origin,yaw:0,roots,bp:path+name,entities:roots.length,cost,
   pads:group.map(v=>v.pad).filter(Boolean),members:group.map(v=>v.member).filter(Boolean)};
 console.log(label,roots.length,cost);
 fs.writeFileSync(root+'commission/'+label.split('-')[0]+'.json',JSON.stringify(data,null,1)+'\n');
}
assert.deepEqual(total,m.cost);
