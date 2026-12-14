// Underfloor ore route. Locations are measured world metres.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/w1/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(folder+'commission/'+k+'.json'));
const {mine,ports}=read('installed');
const xyz=o=>[o.x,o.y,o.z].map(n=>n/100);
const start=xyz(mine.Output0),end=xyz(ports[0].Input0);
assert(!mine.Output0.connected&&!ports[0].Input0.connected);
assert(Math.abs(Math.abs(mine.Output0.yaw)-180)<.01&&Math.abs(ports[0].Input0.yaw)<.01);
const X=start[0]-6,Y=start[1],H=162.75,origin=[1552,83,144],name='HUB-P1-W1-Feed';
const {base,lib,objects,pads,members,runs,small,add,steel,poly,lift,run,line,checked,finish}=
 conveyorKit(folder,origin,start,180,1982500000);
const knot=z=>({loc:z?[-600,0,220]:[0,0,0],arrive:[-600,0,0],leave:[-600,0,0]});
run({points:[knot(false),knot(true)]});
lift(H,90);
poly([[X,100,H],[1518,100,H]]);
poly([[1555,100,H]]);
poly([[1592,100,H],[1592,end[1],H]]);
lift(end[2],180);
poly([end]);
const {maxGrade,tip,length}=finish();
assert(maxGrade<.56&&K.len(K.sub(tip,end))<.001);
for(const {x,y,low,high,kind}of read('feed-final').slice(0,6)){
 assert(kind.startsWith('Landscape')&&high-low<.06);
 const center=[x,y,Math.floor(low)-1];
 const top=y<53?start[2]+2.2-.55:H-.78;
 assert(top>center[2]+2&&center[2]+2>low);
 add(small,center);pads.push({center,small:true,ground:low});
 if(top-center[2]-2>.25)steel([x,y,center[2]+2],[x,y,top],'column');
 const cap=d=>x===1530?[x,y+d,top]:[x+d,y,top];
 steel(cap(-1.4),cap(1.4),'saddle');
}
for(const x of [1548,1564,1580]){
 const z=H-.73;
 steel([x,98.4,z],[x,101.6,z],'saddle');
 for(const y of [98.6,101.4])steel([x,y,z],[x,y,166],'hanger');
}
const bp=K.makeBlueprint(base,name,objects,[11,9,7],'W1 / ore · two lifts and underfloor gantry. Connect ST-101 before opening the mine.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const path='production/F-W1/issue/';
const w=K.writeBlueprint(bp,folder+path,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
const check=K.checkReferences(copy.objects);
assert.deepEqual(check.errors,[]);
assert.equal(check.stats.conveyorLinks,2*(runs.length-1));
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const entities=copy.objects.filter(o=>o.transform).length;
console.log(name,entities,length,maxGrade,cost);
fs.writeFileSync(folder+'commission/feed.json',JSON.stringify({name,bp:path+name,origin,entities,start,end,pads,members,line,runs,checked,length,maxGrade,cost},null,1)+'\n');
