// Eastern copper feeder. Native posts and cable with mast footings on live ground.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/w1/',import.meta.url));
const survey=JSON.parse(fs.readFileSync(folder+'commission/feeder-survey.json'));
const {poles,pads:ground,n,hits}=survey;
assert(n>=240&&!hits.length&&poles.length===5);
const origin=[1524,158,108],name='HUB-P1-W1-Grid';
const {base,lib,objects,pads,members,small,add,steel}=conveyorKit(folder,origin,poles[0],0,1982100000);
for (const [i,[x,y,h]] of poles.slice(1,-1).entries()) {
 const q=ground[i];
 assert(q.x===x&&q.y===y&&q.kind.startsWith('Landscape')&&q.high-q.low<.06&&!q.empty);
 const center=[x,y,Math.floor(q.low)-1], ankle=center[2]+2,top=h-7;
 assert(ankle>q.low&&top>ankle+5);
 add(small,center);pads.push({center,small:true,ground:q.low});
 steel([x,y,ankle],[x,y,top],'mast');
 for(const [u,v] of [[1,0],[0,1]]) {
  const tip=d=>[x+u*d,y+v*d,top-.25];
  steel(tip(-1.3),tip(1.3),'cap');
  for (const d of [-1,1])steel([x,y,top-3],tip(d),'knee');
 }
}
const local=p=>K.mul(K.sub(p,origin),100);
const V=([x,y,z])=>({x,y,z});
const posts=poles.slice(1,-1).map(([x,y,z])=>add(lib.get('Build_PowerPoleMk1_C',['10013']),[x,y,z-7]));
for(let i=1;i<posts.length;i++){
 const a=posts[i-1],b=posts[i],A=a.c[K.powerComp(a)],B=b.c[K.powerComp(b)];
 const from=local(poles[i]),to=local(poles[i+1]);
 assert(K.len(K.sub(from,to))<9000);
 const {e}=add(lib.get('Build_PowerLine_C',['10013']),poles[i+1]);
 e.specialProperties.source=K.objRef(A.instanceName);e.specialProperties.target=K.objRef(B.instanceName);
 const w=e.properties.mWireInstances.values[0].properties;
 w.Locations[0].value=V(from);w.Locations[1].value=V(to);
 w.CachedRelativeLocations[0].value=V(K.sub(from,to));w.CachedRelativeLocations[1].value=V([0,0,0]);
 e.properties.mCachedLength.value=K.len(K.sub(to,from));
 K.addWire(A,e.instanceName);K.addWire(B,e.instanceName);
}
for(let i=1;i<poles.length;i++)assert(K.len(K.sub(poles[i],poles[i-1]))<90);
const bp=K.makeBlueprint(base,name,objects,[5,17,18],'P1 east copper. W1 feeder from quartz branch. Connect the two field ends and hall separately.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const path='production/F-W1/issue/';
fs.mkdirSync(folder+path,{recursive:true});
const w=K.writeBlueprint(bp,folder+path,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
const check=K.checkReferences(copy.objects);
assert.deepEqual(check.errors,[]);
assert.equal(check.stats.wires,4);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const entities=copy.objects.filter(o=>o.transform).length;
console.log(name,entities,cost);
fs.writeFileSync(folder+'commission/grid.json',JSON.stringify({name,bp:path+name,origin,entities,poles,pads,members,cost},null,1)+'\n');
