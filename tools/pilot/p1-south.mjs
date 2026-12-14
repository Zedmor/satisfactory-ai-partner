// Observation deck beyond the existing roof railing. Do not remove the barrier.
import * as K from '../planner/bp-kit.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/p1/',import.meta.url));
const origin=[1372,584,119],name='HUB-P1-South-Deck';
const {base,lib,small,add,steel,objects,members}=conveyorKit(folder,origin,origin,0,1985500000);
const entity=base.objects.find(o=>K.short(o.typePath)==='Build_Foundation_Concrete_8x1_C');
const slab={entity,cls:K.short(entity.typePath),comps:base.objects.filter(o=>o.parentEntityName===entity.instanceName)};
const rail=lib.get('Build_Railing_01_C',['4047']);
for(const y of [576,584,592])add(slab,[1372,y,147.5]);
for(const x of [1368,1376])for(let y=574;y<=594;y+=4)add(rail,[x,y,148]);
for(const x of [1370,1374])add(rail,[x,596,148],K.quatYaw(90));
const ground=JSON.parse(fs.readFileSync(folder+'commission/cliff.json'));
assert.equal(ground.length,4);
for(const x of [1370,1374]){
 for(const y of [580,586]){
  const g=ground.find(q=>q[0]===x&&q[1]===y);
  assert(g[4]&&g[3]==='FGCliffActor'&&g[2]>=120&&g[2]<123);
  const z=Math.floor(g[2])-1;
  add(small,[x,y,z]);
  steel([x,y,z+2],[x,y,146.65],'post');
  steel([x,y,138],[x,y+(y===580?-10:8),146],'knee');
 }
 steel([x,560,145.95],[x,596,145.95],'stringer');
 steel([x,580,124],[x,586,138],'brace');
 steel([x,586,124],[x,580,138],'brace');
}
for(const y of [564,572,580,586,594])steel([1368,y,146.65],[1376,y,146.65],'cap');
for(const y of [580,586])steel([1370,y,125],[1374,y,139],'brace');
const bp=K.makeBlueprint(base,name,objects,[2,5,8],'P1 south cliff observation deck. Check radiation before crossing.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const path='commission/'+name;
const w=K.writeBlueprint(bp,folder+'commission/',name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const roots=copy.objects.filter(o=>o.transform).map(o=>({kind:K.short(o.typePath),xyz:K.add(origin,K.mul(K.tr(o),.01))}));
console.log(name,roots.length,cost);
fs.writeFileSync(folder+'commission/cliff-kit.json',JSON.stringify({name,origin,cost,roots,bp:path,members,yaw:0},null,1));
