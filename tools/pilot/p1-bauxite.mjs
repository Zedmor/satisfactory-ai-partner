// L-03. Local XYZ in world metres, bearings read from UE collision profiles.
// The two ends terminate on machines, avoiding a field splice between two moving conveyor chains.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/l2-live/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(folder+k+'.json'));
const survey=read('bx-first'), port=survey.buffer.Output1, inlet=survey.works.ConveyorAny0;
const xyz=o=>[o.x,o.y,o.z].map(n=>n/100);
const start=xyz(port),end=xyz(inlet),z=start[2],H=end[2],origin=[1116,530,92],name='HUB-P1-BX';
assert(!port.connected&&!inlet.connected&&port.direction===1&&inlet.direction===0);
assert.deepEqual(end,[1248.5,522,137]);
const {base,lib,objects,pads,members,runs,foot,small,merge,add,steel,poly,gradeY:ramp,forward,line,checked,finish}=
 conveyorKit(folder,origin,start,port.yaw,1969300000);
const grade=(H-z)/48,level=y=>z+grade*(y-507);
const supports=[...read('bx-pads1').filter(v=>v.resolved&&v.y!==531),...read('bx-pads2').filter(v=>v.x===990&&[501,535].includes(v.y))];
for(const {x,y,z:g,resolved} of supports){
 assert(resolved);
 const ground=g/100,compact=(x===990&&y<=509)||x===1228||x===1244;
 const center=[x,y,compact?Math.round(ground*2)/2:Math.floor(ground)];
 add(compact?small:foot,center);
 pads.push({center,small:compact,ground});
 const h=x!==990?H:y===501?z:y===555?H-grade*.5:level(y);
 const top=h-.78;
 const high=[x,y,top],low=[x,y,center[2]+(compact?.5:2)];
 if(top>low[2]+.03)steel(low,high,'column');
 const axis=y===562||x===1244?[0,1,0]:[1,0,0];
 const cap=(s)=>K.add(high,K.mul(axis,s));
 // Shorten the south side at the west wall to clear the water tie-in below.
 steel(cap(-1.9),cap(x===1244?.68:1.9),'cap');
 if(top-low[2]>9){
  // Knee braces stiffen the cross-heads without occupying the adjoining belt lanes.
  for(const s of x===1244?[-1]:[-1,1])steel([x,y,top-2.75],cap(1.8*s),'knee');
 }
}
for(const [a,b,c] of [[[990,555,level(555)-.95],[990,562,136],[996,562,136]],[[1220,562,136],[1228,562,136],[1228,556,136]],[[1228,534,136],[1228,522,136],[1244,522,136]]]){
 steel(a,b,'turn');steel(b,c,'turn');
 steel(K.sub(a,[0,0,6]),b,'brace');
}
steel([1244,522,135.85],[1247.75,522,135.85],'receiver');
steel([1244,522,132],[1247.5,522,135.85],'brace');
const join=K.add(start,K.mul(forward,3.2));
poly([join,[990,join[1],z],[990,505,z]]);
// Parabolic transitions start and end level. Maximum slope 0.44.
ramp([[505,z,0],[509,level(509),grade],[533,level(533),grade]]);
ramp([[533,level(533),grade],[553,level(553),grade],[557,H,0]]);
poly([[990,562,H],[1024,562,H]]);
for(let x=1052;x<=1220;x+=28)poly([[x,562,H]]);
poly([[1228,562,H],[1228,534,H]]);
poly([[1228,522,H],[1246.5,522,H]]);
const {maxGrade,tip,last,length}=finish();
assert(maxGrade<.45&&K.len(K.sub(tip,K.sub(end,[2,0,0])))<1e-5);
const merger=K.sub(end,[1,0,0]);
const receiver=add(merge,merger);
K.connect(last,'ConveyorAny1',receiver,'Input1');
assert(!receiver.c.Output1.properties?.mConnectedComponent);
const bp=K.makeBlueprint(base,name,objects,[34,10,7],'L-03   /   Bauxite, 120 per min. Set out on surveyed BX piers. Connect receiver before bin.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const w=K.writeBlueprint(bp,folder,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
const check=K.checkReferences(copy.objects);
assert.deepEqual(check.errors,[]);
assert.equal(check.stats.conveyorLinks,2*runs.length);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
assert.equal(copy.objects.length,objects.length);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const entities=copy.objects.filter(o=>o.transform).length;
console.log(name,entities,runs.length,length,maxGrade,pads.length,checked.length,cost);
fs.writeFileSync(folder+'bx.json',JSON.stringify({name,origin,anchor:[1118,532,92],entities,start,end,merger,pads,members,line,runs,checked,length,maxGrade,cost},null,1)+'\n');
