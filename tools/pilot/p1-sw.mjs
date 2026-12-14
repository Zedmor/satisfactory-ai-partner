// P1 southwest service walk around the tall rock south of the cliff deck.
import * as K from '../planner/bp-kit.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/p1/',import.meta.url));
const origin=[1360,608,104],name='HUB-P1-SW-Walk';
const {base,lib,small,add,steel,objects,members}=conveyorKit(folder,origin,origin,0,1972400000);
const entity=base.objects.find(o=>K.short(o.typePath)==='Build_Foundation_Concrete_8x1_C');
const slab={entity,cls:K.short(entity.typePath),comps:base.objects.filter(o=>o.parentEntityName===entity.instanceName)};
const rail=lib.get('Build_Railing_01_C',['4047']);
const survey=JSON.parse(fs.readFileSync(folder+'commission/sw-survey.json'));
assert.equal(survey.hits.length,0);
assert.equal(survey.bearings.length,30);
const pads=[];
for(let y=592;y<=624;y+=8)add(slab,[1356,y,147.5]);
add(slab,[1364,592,147.5]);
for(let y=590;y<=626;y+=4){
 add(rail,[1352,y,148]);
 if(y>596)add(rail,[1360,y,148]);
}
for(const [y,xs] of [[588,[1354,1358,1362,1366]],[596,[1362,1366]],[628,[1354,1358]]])
 for(const x of xs)add(rail,[x,y,148],K.quatYaw(90));
for(const x of [1354,1358]){
 steel([x,588,146],[x,628,146],'stringer');
 steel([x,592,127],[x,610,139],'lateral');
 steel([x,610,141],[x,624,129],'lateral');
}
for(const y of [590,594])steel([1358,y,146],[1368,y,146],'stringer');
for(const y of [592,600,610,616,624])steel([1352,y,146.65],[1360,y,146.65],'cap');
steel([1364,588,146.65],[1364,596,146.65],'cap');
for(let i=0;i<30;i+=5){
 const [x,y]=survey.bearings[i];
 assert([1354,1358].includes(x)&&[592,610,624].includes(y));
 const samples=survey.bearings.slice(i,i+5);
 assert(samples.every(v=>v[4]&&Math.abs(v[0]-x)<1&&Math.abs(v[1]-y)<1));
 const levels=samples.map(v=>v[2]);
 const z=Math.floor(Math.min(...levels));
 assert(z>=104&&Math.max(...levels)-z<2);
 add(small,[x,y,z]);pads.push([x,y,z]);
 steel([x,y,z+2],[x,y,146],'column');
 if(y>592)steel([x,y,140],[x,y-5,146],'knee');
 if(y<624)steel([x,y,140],[x,y+5,146],'knee');
 if(x===1354){
  steel([1354,y,z+4],[1358,y,138],'brace');
  steel([1358,y,z+4],[1354,y,138],'brace');
 }
}
for(const y of [590,594])steel([1358,592,140],[1364,y,146],'knee');
assert.equal(new Set(pads.map(p=>p.join())).size,6);
const bp=K.makeBlueprint(base,name,objects,[2,5,6],'P1 / Southwest service walk. Keep the east rail. Deck at 148 m. Verify exposure before leaving shelter.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const w=K.writeBlueprint(bp,folder+'commission/',name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const roots=copy.objects.filter(o=>o.transform).map(o=>({kind:K.short(o.typePath),xyz:K.add(origin,K.mul(K.tr(o),.01))}));
assert.equal(roots.length,38+members.length);
console.log(name,roots.length,cost);
fs.writeFileSync(folder+'commission/sw-kit.json',JSON.stringify({name,origin,cost,roots,pads,members,yaw:0},null,1));
