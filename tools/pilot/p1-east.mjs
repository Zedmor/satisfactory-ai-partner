// East evacuation walkway. Tie into the south deck end caps at X 1376.
// Keep both existing rails. Only cross by jumping onto a verified landing.
import * as K from '../planner/bp-kit.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/p1/',import.meta.url));
const origin=[1424,590,101],name='HUB-P1-East-Walk';
const {base,lib,small,add,steel,objects,members}=conveyorKit(folder,origin,origin,0,1972100000);
const entity=base.objects.find(o=>K.short(o.typePath)==='Build_Foundation_Concrete_8x1_C');
const slab={entity,cls:K.short(entity.typePath),comps:base.objects.filter(o=>o.parentEntityName===entity.instanceName)};
const rail=lib.get('Build_Railing_01_C',['4047']);
const survey=JSON.parse(fs.readFileSync(folder+'commission/east-survey.json'));
assert.equal(survey.hits.length,0);
assert.equal(survey.bearings.length,50);
const pads=[];
for(let x=1380;x<=1468;x+=8)add(slab,[x,590,147.5]);
for(const y of [586,594])for(let x=1378;x<=1470;x+=4)add(rail,[x,y,148],K.quatYaw(90));
for(const y of [588,592])add(rail,[1472,y,148]);
for(const y of [588,592]){
 steel([1376,y,146],[1472,y,146],'stringer');
 // A 32 m span above the outcrop. The trusses stay below the walking surface.
 steel([1376,y,146],[1384,y,144.7],'haunch');
 steel([1384,y,144.7],[1400,y,144.7],'chord');
 steel([1400,y,144.7],[1408,y,146],'haunch');
 for(let x=1384;x<1400;x+=4)steel([x,y,144.7],[x+4,y,146],'web');
}
for(const x of [1376.4,1384,1392,1400,1408,1416,1424,1432,1440,1448,1456,1464,1468]){
 steel([x,586,146.65],[x,594,146.65],'cap');
}
for(let i=0;i<50;i+=5){
 const [x,y]=survey.bearings[i];
 assert([1408,1424,1440,1456,1468].includes(x)&&[588,592].includes(y));
 const samples=survey.bearings.slice(i,i+5);
 assert(samples.every(v=>v[4]&&Math.abs(v[0]-x)<1&&Math.abs(v[1]-y)<1));
 const levels=samples.map(v=>v[2]);
 const z=Math.max(Math.floor(Math.min(...levels)),Math.ceil(Math.max(...levels)-1.5));
 assert(z>=101&&Math.max(...levels)-z<4);
 add(small,[x,y,z]);pads.push([x,y,z]);
 steel([x,y,z+2],[x,y,146],'column');
 steel([x,y,139],[x-6,y,146],'knee');
 if(x<1468)steel([x,y,139],[x+6,y,146],'knee');
 if(y===588){
  steel([x,588,z+3],[x,592,138],'brace');
  steel([x,592,z+3],[x,588,138],'brace');
 }
}
for(const y of [588,592]){
 steel([1424,y,120],[1440,y,137],'lateral');
 steel([1456,y,137],[1468,y,108],'lateral');
}
assert.equal(new Set(pads.map(p=>p.join())).size,10);
const bp=K.makeBlueprint(base,name,objects,[12,1,7],'P1 / East service walk. Keep the west rail. Deck at 148 m. Verify exposure before leaving shelter.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const w=K.writeBlueprint(bp,folder+'commission/',name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const roots=copy.objects.filter(o=>o.transform).map(o=>({kind:K.short(o.typePath),xyz:K.add(origin,K.mul(K.tr(o),.01))}));
assert.equal(roots.length,72+members.length);
console.log(name,roots.length,cost);
fs.writeFileSync(folder+'commission/east-kit.json',JSON.stringify({name,origin,cost,roots,pads,members,yaw:0},null,1));
