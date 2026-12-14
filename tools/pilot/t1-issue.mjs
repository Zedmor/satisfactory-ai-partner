// North propulsion bays. Pass --rockets to issue T2. Validate builder output and add structure at the surveyed world positions.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/t1-propulsion/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(root+k+'.json'));
const rocket=process.argv.includes('--rockets'), site=rocket?'F-T2':'F-T1';
const folder=rocket?'commission/t2/':'commission/', y0=rocket?750:816;
const path='production/'+site+'/',base=root+path+'bp/'+site+'-Mk2-ASSEMBLED';
const full=K.loadBlueprint(base+'.sbp',base+'.sbpcfg');
assert(read('base-summary').pass);
assert.deepEqual(read('project').packages.find(p=>p.id===site).footprint,{x0:688,x1:768,y0:rocket?728:792,y1:rocket?776:840,z:160});
const {ground,pads:corners,scan}=read(folder+(rocket?'bearing-4':'foundations'));
if(!rocket){
// Keep both physical tower conductors clear. Their anchors are 12.2 m apart.
const shift=read('commission/shifted');
for(const [i,[x,y]]of [[692,816],[708,836]].entries()){
 const k=ground.findIndex(p=>p[0]===x&&p[1]===y);
 assert(k>=0);
 ground[k]=shift.ground[i];
 corners.splice(4*k,4,...shift.pads.slice(4*i,4*i+4));
}
scan.push(...shift.scan);
}
const {deck}=read(folder+(rocket?'surface-north2':'surface1'));
assert(ground.length===15&&corners.length===60&&[...ground,...corners].every(r=>r[4]&&r[3]==='LandscapeStreamingProxy'));
assert(deck.length===273&&scan.length>=200&&[...deck,...scan].every(p=>!p.hit));
const origin=[728,y0,rocket?122:116],name=rocket?'HUB-P1-T2-Rockets-R4':'HUB-P1-T1-Motors',yaw=0;
const v=([x,y,z])=>({x,y,z});
const local=p=>K.sub(p,origin),cm=p=>K.mul(local(p),100);
const world=p=>K.add(origin,K.mul(p,.01));
const kit=conveyorKit(root,[0,0,0],[0,0,0],0,1983300000);
const {lib,small,add,steel}=kit;
const member=(p,q,role)=>steel(local(p),local(q),role);
const pads=[];
function padTop(i){
 const z=corners.slice(i*4,i*4+4).map(p=>p[2]);
 return Math.floor(Math.max(ground[i][2],...z)+(rocket ? .35 : 0))+1;
}
for(const [i,[x,y,z]] of ground.entries()){
 const heights=corners.slice(i*4,i*4+4).map(p=>p[2]);
 const top=padTop(i),center=[x,y,top-2];
 assert([...heights,z].every(h=>h<top&&h>top-4));
 add(small,local(center));pads.push({center,ground:z,small:true});
 member([x,y,top],[x,y,158.7],'column');
 if(y!==y0+20)member([x,y,153],[x,y+5,158.7],'knee');
 if(y!==y0-20)member([x,y,153],[x,y-5,158.7],'knee');
 if(x<760)member([x,y,154],[x+4,y,158],'knee');
 if(x>692)member([x,y,154],[x-4,y,158],'knee');
 if(i<5)member([x,y0-24,158.7],[x,y0+24,158.7],'crosshead');
 // Keep the south-west opening clear for the existing transmission line.
 if(rocket&&y===744){
   member([x,y,146],[x,730,158.7],'brace');
   if(x===700)member([x,y,146],[689,730,158],'brace');
 }
 if(rocket&&x===692&&y===752)member([692,750,158.7],[692,753,158.7],'crosshead');
 if(rocket&&y===766)member([x,y,150],[x,770,158],'knee');
 if((!rocket&&x===692&&y===796)||(rocket&&x===708&&y!==744)||x===744){
   const next=ground.find(p=>p[0]>x&&p[1]===y);
   member([x,y,top],[next[0],y,151],'brace');
   const elevation=rocket?padTop(ground.indexOf(next)):Math.floor(next[2])+2;
   member([next[0],y,elevation],[x,y,151],'brace');
 }
}
if(rocket)for(const y of [744,766])member([688,y,158],[724,y,158],'girder');
for(const y of [y0-20,y0,y0+20])member([688,y,158],[768,y,158],'girder');
const cls=o=>K.short(o.typePath);
const entities=full.objects.filter(o=>o.transform),offset=cm([728,y0,160]);
const machine=entities.find(o=>cls(o)==='Build_ManufacturerMk1_C');
assert.equal(K.short(machine.properties.mCurrentRecipe.value.pathName),rocket?'Recipe_SpaceElevatorPart_8_C':'Recipe_MotorTurbo_C');
if(rocket){
 const recipe=machine.properties.mCurrentRecipe.value;
 const canon=read('../../recipe-paths')[K.short(recipe.pathName)];
 assert.equal(canon,'/Game/FactoryGame/Recipes/SpaceElevatorParts/Recipe_SpaceElevatorPart_8.Recipe_SpaceElevatorPart_8_C');
 recipe.pathName=canon;
}
assert(Math.abs(machine.properties.mPendingPotential.value-(rocket ? .60 : .32))<.0001);
assert.deepEqual(machine.transform.rotation,{x:0,y:0,z:0,w:1});
const surveyed=read('../r1/survey/machines');
assert.equal(surveyed.length,7);
for(const port of ['Input0','Input1','Input2','Input3','Output0']){
 const connected=full.objects.find(o=>o.instanceName===machine.instanceName+'.'+port).properties.mConnectedComponent.value.pathName;
 const lift=entities.find(o=>o.instanceName===connected.slice(0,connected.lastIndexOf('.')));
 assert(cls(lift).startsWith('Build_ConveyorLift'));
 const delta=K.sub(K.tr(lift),K.tr(machine));
 for(const a of surveyed){
  const [u,w,z]=a.local_cm[port],gap=(delta[1]-u)*(port.startsWith('Input')?-1:1);
  assert(delta[0]===-w&&z===100&&gap>=100&&gap<=300);
 }
}
for(const o of entities){
 o.transform.translation=v(K.add(K.tr(o),offset));
 if(cls(o)==='Build_PowerLine_C'){
   for(const x of o.properties.mWireInstances.values[0].properties.Locations)
    x.value=v(K.add([x.value.x,x.value.y,x.value.z],offset));
 }
}
const handle=e=>({e,c:Object.fromEntries(full.objects.filter(o=>o.parentEntityName===e.instanceName).map(o=>[K.short(o.instanceName),o]))});
const poles=entities.filter(o=>cls(o)==='Build_PowerPoleMk1_C').map(handle);
const [head,inner]=poles;
assert.deepEqual(world(K.tr(head.e)),[689.5,y0+23,160]);
// Move service pole away from doorway. External feeder enters through the open west bay.
head.e.transform.translation.y-=900;
const service=world(K.tr(head.e)),wires=[];
const lights=entities.filter(o=>cls(o)==='Build_CeilingLight_C').map(handle);
assert.equal(lights.length,8);
const position=h=>K.add(K.tr(h.e),lights.includes(h)?[0,-600,-60]:[0,0,700]);
const wire=entities.find(o=>cls(o)==='Build_PowerLine_C'&&o.specialProperties.source.pathName===head.c.PowerConnection.instanceName);
function span(e,from,to){
 const w=e.properties.mWireInstances.values[0].properties;
 w.Locations[0].value=v(from);w.Locations[1].value=v(to);
 w.CachedRelativeLocations[0].value=v(K.sub(from,to));w.CachedRelativeLocations[1].value=v([0,0,0]);
 e.properties.mCachedLength.value=K.len(K.sub(to,from));
 assert(e.properties.mCachedLength.value<8000);
}
span(wire,position(head),position(inner));
for(const [pole,y] of [[head,y0+20],[inner,y0-4]]){
 const branch=[pole,...lights.filter(o=>world(K.tr(o.e))[1]===y).sort((a,b)=>K.tr(a.e)[0]-K.tr(b.e)[0])];
 assert.equal(branch.length,5);
 for(let i=1;i<branch.length;i++){
  const [a,b]=branch.slice(i-1,i+1),[from,to]=[a,b].map(position);
  const e=K.jclone(wire);
  e.instanceName=e.instanceName.replace(/\d+$/,String(1983700000+wires.length));
  e.transform.translation=v(to);
  const [p,q]=[a.c.PowerConnection,b.c.PowerConnection];
  e.specialProperties.source=K.objRef(p.instanceName);e.specialProperties.target=K.objRef(q.instanceName);
  span(e,from,to);K.addWire(p,e.instanceName);K.addWire(q,e.instanceName);wires.push(e);
 }
}
const labels=rocket?[
 ['T2   ROCKETS','0.6/MIN   MN-101'],['101   COOLING','1.8/MIN   N3'],['102   FUSED FRAME','0.6/MIN   N2'],
 ['103   ENGINE','1.5/MIN   HM-1'],['104   TURBO MOTOR','0.6/MIN   T1'],['105   ROCKETS','0.6/MIN   OUT']
]:[['T1   TURBO MOTOR','0.6/MIN   MN-101'],['101   COOLING','2.4/MIN   N3'],['102   MOTOR','2.4/MIN   HM-1'],['103   RADIO','1.2/MIN   R1'],['104   RUBBER','14.4/MIN   HM-1'],['105   TURBO MOTOR','0.6/MIN   OUT']];
const signs=entities.filter(o=>cls(o)==='Build_StandaloneWidgetSign_SmallVeryWide_C');
assert.equal(signs.length,labels.length);
for(const [i,o]of signs.entries())o.properties.mPrefabTextElementSaveData.values.forEach((p,j)=>p.properties.Text.value=labels[i][j]??'');
const glass=new Set(entities.filter(o=>cls(o)==='Build_Wall_Concrete_8x4_Window_01_C').map(o=>o.instanceName));
const objects=[...full.objects.filter(o=>!glass.has(o.parentEntityName||o.instanceName)),...kit.objects,...wires];
K.emptyInventories({all:objects});
const bp=K.makeBlueprint(full,name,objects,[10,6,16],rocket?'T2 · Rocket bay. 0.6 Thermal Propulsion Rockets/min. West feeder. Open bays, deferred glazing.':'T1 · Motor bay. 0.6 Turbo Motors/min. West feeder. Open bays, deferred glazing. Keep southwest power corridor clear.');
const gd=loadGameData().gameData;
bp.header.itemCosts=stampCost(objects,gd.buildings,{loaded:[...lib.loaded,'8371','11161','11708'],bps:lib.bps});
K.fixStructSizes(bp.objects,bp.header.saveVersion);
const w=K.writeBlueprint(bp,root+path+'issue/',name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
const check=K.checkReferences(copy.objects);
assert.deepEqual(check.errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const list=copy.objects.filter(o=>o.transform);
for(const t of copy.objects)for(const s of t.properties?.mInventoryStacks?.values??[])assert(!s.properties.Item.value.itemReference.pathName);
const members=kit.members.map(m=>({...m,p:world(K.mul(m.p,100)),q:world(K.mul(m.q,100))}));
const lines=[0,-12.2].map(dy=>[[668,798.106953125+dy,152.377060546875],[788.001328125,950.12625+dy,139.9941796875]]);
const separation=lines.map(([a,b])=>{
 const u=K.unit(K.sub(b,a));
 const samples=members.flatMap(({p,q})=>Array.from({length:101},(_,i)=>K.add(p,K.mul(K.sub(q,p),i/100))));
 return Math.min(...samples.map(c=>K.len(K.cross(K.sub(c,a),u))));
});
console.log("Minimum distance to conductor chords (m)",separation);
assert(separation.every(n=>n>3));
const roots=list.map(o=>({kind:cls(o),xyz:world(K.tr(o))}));
// Native placement centres the asymmetric hall one metre north of its model anchor.
const stake=K.add(origin,[0,1,0]);
const data={name,bp:path+'issue/'+name,modelOrigin:origin,origin:stake,yaw,entities:list.length,pads,members,roots,service,cost,links:check.stats,lines,separation,glass:glass.size};
console.log(name,list.length,cost,check.stats,service);
fs.writeFileSync(root+folder+'works.json',JSON.stringify(data,null,1)+'\n');
