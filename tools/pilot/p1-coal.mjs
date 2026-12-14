// L-01, coal and power service. Native field splices at the mine and at Works.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/l2-live/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(folder+k+'.json'));
const survey=read('coal-pier'),mine=read('coal-miner');
const xyz=o=>[o.x,o.y,o.z].map(n=>n/100);
const source=xyz(mine.belt.Output0),end=xyz(survey.hall.ConveyorAny0),z=source[2],H=end[2];
const name='HUB-P1-Coal',origin=[1376,636,88],start=[1525,746,z];
const {base,lib,objects,pads,members,runs,foot,small,add,steel,poly,gradeY,line,checked,finish}=
 conveyorKit(folder,origin,start,-90,1970400000);
assert.deepEqual(end,[1248.5,520,138.5]);
const slope=(H-z)/92, level=y=>z+(744-y)*slope, lift=3/16;
const node=y=>[y,level(y),-slope];
gradeY([[746,z,0],node(742),node(710)]);
gradeY([node(710),node(676)]);
gradeY([node(676),node(654),[650,H,0]]);
poly([[1525,640,H],[1488,640,H]]);
for(const x of [1440,1392,1344,1316])poly([[x,640,H]]);
poly([[1304,640,H],[1304,616,H]]);
poly([[1304,612,H],[1280,612,H]]);
poly([[1249,612,H]]);
poly([[1225,612,H],[1225,604,H]]);
gradeY([[604,H,0],[600,H+2*lift,-lift],[588,H+14*lift,-lift],[584,H+3,0]]);
poly([[1225,548,H+3]]);
gradeY([[548,H+3,0],[544,H+14*lift,lift],[532,H+2*lift,lift],[528,H,0]]);
poly([[1225,520,H],[1241,520,H]]);
const {maxGrade,tip,length}=finish();
assert(maxGrade<.45&&K.len(K.sub(tip,K.sub(end,[7.5,0,0])))<1e-5);
const supports=[...survey.rows.filter(r=>![1516,1241].includes(r.x)),...read('coal-pad-revised')];
const poles=[xyz(survey.station.PowerConnection),...[1344,1416,1488].map(x=>[x,643,H+6]),[1522,702,level(702)+6],xyz(mine.electric.PowerInput)];
for(const {x,y,z:g,resolved} of supports){
 assert(resolved);
 const ground=g/100,compact=x<=1227||[616,745].includes(y);
 const center=[x,y,compact?Math.round(ground*2)/2:Math.floor(ground)];
 // Rev B. The concrete intake deck replaces the original tall pillar here.
 // Retain its cap and stub column, both now seated on the intake deck.
 if(y!==745){
   add(compact?small:foot,center);
   pads.push({center,small:compact,ground});
 }
 const h=x===1525?(y===745?z+slope/8:y===650?H:level(y)):
       x===1225?(y===594?H+1.5:y===571||y===548?H+3:H):H;
 const top=h-.78,high=[x,y,top],low=[x,y,center[2]+(compact?.5:2)];
 assert(top>low[2]);
 steel(low,high,'column');
 const axis=y===640||y===612?[0,1,0]:[1,0,0];
 const cap=s=>K.add(high,K.mul(axis,s));
 const p=poles.slice(1,-1).find(([X,Y])=>Math.hypot(x-X,y-Y)<3.1);
 const a=p&&x===1525?-3.6:-1.8,b=p&&x!==1525?3.6:1.8;
 steel(cap(a),cap(b),'cap');
 if(top-low[2]>6)for(const s of [a+.15,b-.15])steel([x,y,top-2.75],cap(s),'knee');
}
for(const [a,b,c]of [
 [[1525,650,H],[1525,640,H],[1512,640,H]],
 [[1316,640,H],[1304,640,H],[1304,630,H]],
 [[1304,616,H],[1304,612,H],[1280,612,H]],
 [[1227,612,H],[1225,612,H],[1225,594,H+1.5]],
 [[1225,525,H],[1225,520,H],[1244,520,H]]]){
 const [A,B,C]=[a,b,c].map(p=>K.sub(p,[0,0,1.02]));
 steel(A,B,'turn');steel(B,C,'turn');steel(K.sub(a,[0,0,6]),B,'brace');
}
steel([1244,520.15,136.22],[1244,520,137.48],'receiver');
steel([1244,522,133],[1241,520,137.48],'brace');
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
const bp=K.makeBlueprint(base,name,objects,[40,32,8],'L-01 B   /   60 coal per min. Use HUB-P1-Intake at east end. Field join Works and both grid feeders.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const w=K.writeBlueprint(bp,folder,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
const check=K.checkReferences(copy.objects);
assert.deepEqual(check.errors,[]);
assert.equal(check.stats.conveyorLinks,2*(runs.length-1));
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
assert.equal(copy.objects.length,objects.length);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const entities=copy.objects.filter(o=>o.transform).length;
console.log(name,entities,runs.length,length,maxGrade,pads.length,checked.length,cost);
const bounds={};
for(const o of copy.objects.filter(o=>o.transform)){
 const part=bounds[K.short(o.typePath)]??={n:0,v:[]};
 part.n++;
 K.tr(o).forEach((v,i)=>{
   const m=v/100+origin[i];
   part.v[i*2]=Math.min(m,part.v[i*2]??m);
   part.v[i*2+1]=Math.max(m,part.v[i*2+1]??m);
 });
}
fs.writeFileSync(folder+'coal.json',JSON.stringify({name,origin,anchor:[1375,634,88],entities,start,source,tip,end,poles,pads,members,line,runs,checked,length,maxGrade,cost,bounds},null,1)+'\n');
