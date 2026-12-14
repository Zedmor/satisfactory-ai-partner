// C1 surveyed miner riser and elevated Mk.3 limestone run.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/c1/',import.meta.url));
const {mine,pts,inlet}=JSON.parse(fs.readFileSync(folder+'commission/intake.json'));
const xyz=o=>[o.x,o.y,o.z].map(n=>n/100);
const start=xyz(mine.Output0),end=xyz(inlet);
assert(!mine.Output0.connected&&!inlet.connected);
assert(Math.abs(mine.Output0.yaw-90)<.01&&Math.abs(Math.abs(inlet.yaw)-180)<.01);
const [X,Y,Z]=start,[A,B,H]=end,origin=[832,-740,108],name='HUB-C1-Feed';
const {base,lib,objects,pads,members,runs,small,add,steel,poly,lift,line,checked,finish}=
 conveyorKit(folder,origin,start,90,1977200000);
poly([[X,-745,Z]]);
lift(H,90);
poly([[X,-716,H]]);
poly([[X,B,H],[A,B,H]]);
const {maxGrade,tip,last,length}=finish();
assert(maxGrade<.01&&K.len(K.sub(tip,end))<.001);
for(const {x,y,z,resolved} of pts){
 assert(resolved);
 const ground=z/100,center=[x,y,Math.floor(ground)-1];
 add(small,center);
 pads.push({center,small:true,ground});
 const top=(y===-745?Z:H)-.78;
 const high=[x,y,top],low=[x,y,center[2]+2];
 assert(top>low[2]);
 steel(low,high,'column');
 const cap=d=>x===X?[x+d,y,top]:[x,y+d,top];
 steel(cap(-1.7),cap(1.7),'cap');
 if(top-low[2]>4)for(const t of [-1.6,1.6])steel([x,y,top-2.5],cap(t),'knee');
}
for(const [a,b] of [[[X,-745,H-1],[X,-731,H-1]],[[X,-731,H-1],[X,-716,H-1]],
 [[X,-716,H-1],[802,B,H-1]],[[802,B,H-1],[819,B,H-1]],[[819,B,H-1],[824,B,H-1]]])steel(a,b,'stringer');
const trace=JSON.parse(fs.readFileSync(folder+'commission/feeder-terrain.json'));
const poles=[[791.18547,-826.43305,107.25788]];
for(const [j,h] of [[5,127],[0,134],[1,140],[2,150]]){
 const {x,y,z,resolved}=trace[j];assert(resolved);
 const ground=z/100,center=[x,y,Math.floor(ground)-1];
 add(small,center);pads.push({center,ground,small:true});
 steel([x,y,center[2]+2],[x,y,h-7],'mast');
 steel([x-.8,y,h-7.25],[x+.8,y,h-7.25],'cap');
 poles.push([x,y,h]);
}
poles.push([863,-686.25,151]);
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

const bp=K.makeBlueprint(base,name,objects,[10,14,11],'C1   /   Limestone to ST102. Join the receiver before the miner.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const path='production/F-C1/issue/';
const w=K.writeBlueprint(bp,folder+path,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
const check=K.checkReferences(copy.objects);
assert.deepEqual(check.errors,[]);
assert.equal(check.stats.conveyorLinks,2*(runs.length-1));
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const entities=copy.objects.filter(o=>o.transform).length;
console.log(name,entities,length,cost);
fs.writeFileSync(folder+'commission/feed.json',JSON.stringify({name,bp:path+name,origin,anchor:[833,-738,108],entities,start,end,poles,pads,members,line,runs,checked,length,cost},null,1)+'\n');
