// C7 cube bay. Price the measured supports with the builder's assembled hall.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/c7-cubes/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(root+k+'.json'));
const path='production/F-C7/',base=root+path+'bp/F-C7-Mk2-ASSEMBLED';
const full=K.loadBlueprint(base+'.sbp',base+'.sbpcfg');
assert(read('base-summary').pass);
assert.deepEqual(read('project').packages.find(p=>p.id==='F-C7').footprint,{x0:1388,x1:1444,y0:80,y1:112,z:176});
const {ground,pads:corners,scan}=read('commission/bearing-4');
const deck=read('commission/deck-north');
assert(ground.length===12&&corners.length===48&&[...ground,...corners].every(r=>r[4]&&r[3]==='LandscapeStreamingProxy'));
assert(deck.length===135&&scan.length>=200&&[...deck,...scan].every(p=>!p.hit));
const origin=[1416,96,128],name='HUB-P1-C7-Cubes-R3',yaw=0;
const v=([x,y,z])=>({x,y,z});
const local=p=>K.sub(p,origin),cm=p=>K.mul(local(p),100);
const world=p=>K.add(origin,K.mul(p,.01));
const kit=conveyorKit(root,[0,0,0],[0,0,0],0,1983800000);
const {lib,small,add,steel}=kit;
const member=(p,q,role)=>steel(local(p),local(q),role);
const pads=ground.map(([x,y,z],i)=>{
 const heights=[z,...corners.slice(i*4,i*4+4).map(p=>p[2])];
 const top=Math.ceil((Math.max(...heights)+.25)*10)/10,center=[x,y,top-2];
 assert(Math.min(...heights)>top-2&&Math.max(...heights)<top);
 add(small,local(center));
 return {center,ground:z,small:true};
});
for(const [i,{center:[x,y,z]}]of pads.entries()){
 member([x,y,z+2],[x,y,174.7],'column');
 if(y<108)member([x,y,169],[x,y+4,174.7],'knee');
 if(y>88)member([x,y,169],[x,y-4,174.7],'knee');
 if(x<1436)member([x,y,170],[x+4,y,174],'knee');
 if(x>1396)member([x,y,170],[x-4,y,174],'knee');
 if(i<4)member([x,80,174.7],[x,112,174.7],'crosshead');
 if(i%4===0||i%4===2){
   const [u,w,h]=pads[i+1].center;
   member([x,y,z+2],[u,w,168],'brace');
   member([u,w,h+2],[x,y,168],'brace');
 }
 if(i%4===0||i%4===3){
  if(i>=8)continue;
  const [u,w,h]=pads[i+4].center;
  member([x,y,z+2],[u,w,168],'brace');
  member([u,w,h+2],[x,y,168],'brace');
 }
}
// Warren trusses carry the deck across the unobstructed 32 m strip.
assert(read('commission/span').every(r=>!r.hit));
for(const y of [84,96,108]){
 member([1388,y,174],[1444,y,174],'girder');
 member([1404,y,169],[1436,y,169],'truss');
 for(let i=0;i<8;i++){
   const x=1404+4*i;
   member([x,y,i%2?174:169],[x+4,y,i%2?169:174],'truss');
 }
}
const cls=o=>K.short(o.typePath);
const entities=full.objects.filter(o=>o.transform),offset=cm([1416,96,176]);
const machine=entities.find(o=>cls(o)==='Build_AssemblerMk1_C');
const recipe='Recipe_PressureConversionCube_C';
assert.equal(K.short(machine.properties.mCurrentRecipe.value.pathName),recipe);
assert.equal(machine.properties.mPendingPotential.value,.25);
const canonical=read('../../recipe-paths')[recipe];
if(canonical)machine.properties.mCurrentRecipe.value.pathName=canonical;
else if(!process.argv.includes('--study'))throw Error('Confirm recipe path in save after Particle Enrichment');
for(const o of entities){
 o.transform.translation=v(K.add(K.tr(o),offset));
 if(cls(o)==='Build_PowerLine_C'){
   for(const x of o.properties.mWireInstances.values[0].properties.Locations)
    x.value=v(K.add([x.value.x,x.value.y,x.value.z],offset));
 }
}
const handle=e=>({e,c:Object.fromEntries(full.objects.filter(o=>o.parentEntityName===e.instanceName).map(o=>[K.short(o.instanceName),o]))});
const [inner,head]=entities.filter(o=>cls(o)==='Build_PowerPoleMk1_C').map(handle);
assert.deepEqual(world(K.tr(head.e)),[1442.5,111,176]);
head.e.transform.translation.y-=1100;
const service=world(K.tr(head.e)),wires=[];
const lights=entities.filter(o=>cls(o)==='Build_CeilingLight_C').map(handle);
assert.equal(lights.length,3);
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
wire.transform.translation=v(position(inner));
const branch=[head,...lights.sort((a,b)=>K.tr(b.e)[0]-K.tr(a.e)[0])];
 for(let i=1;i<branch.length;i++){
  const [a,b]=branch.slice(i-1,i+1),[from,to]=[a,b].map(position);
  const e=K.jclone(wire);
  e.instanceName=e.instanceName.replace(/\d+$/,String(1983700000+wires.length));
  e.transform.translation=v(to);
  const [p,q]=[a.c.PowerConnection,b.c.PowerConnection];
  e.specialProperties.source=K.objRef(p.instanceName);e.specialProperties.target=K.objRef(q.instanceName);
  span(e,from,to);K.addWire(p,e.instanceName);K.addWire(q,e.instanceName);wires.push(e);
 }
const labels=[['C7   CUBES','0.25/MIN  AS-101'],['101   FUSED FRAME','0.25/MIN   N2'],['102   RADIO','0.5/MIN   R1'],['103   CUBE','0.25/MIN   OUT']];
const signs=entities.filter(o=>cls(o)==='Build_StandaloneWidgetSign_SmallVeryWide_C');
assert.equal(signs.length,labels.length);
for(const [i,o]of signs.entries())o.properties.mPrefabTextElementSaveData.values.forEach((p,j)=>p.properties.Text.value=labels[i][j]??'');
const glass=new Set(entities.filter(o=>cls(o)==='Build_Wall_Concrete_8x4_Window_01_C').map(o=>o.instanceName));
const objects=[...full.objects.filter(o=>!glass.has(o.parentEntityName||o.instanceName)),...kit.objects,...wires];
K.emptyInventories({all:objects});
const bp=K.makeBlueprint(full,name,objects,[7,4,15],'C7 · Pressure Conversion Cubes. 0.25/min. East feeder, ST-103 to accelerator.');
const gd=loadGameData().gameData;
bp.header.itemCosts=stampCost(objects,gd.buildings,{loaded:[...lib.loaded,'8371','11161','11708'],bps:lib.bps});
K.fixStructSizes(bp.objects,bp.header.saveVersion);
if(process.argv.includes('--study')){
 const report=K.checkReferences(bp.objects);
 assert.deepEqual(report.errors,[]);
 assert.equal(report.stats.conveyorLinks,36);
 assert.equal(report.stats.wires,10);
 console.log('Study only',report.stats,bp.header.itemCosts.map(([k,n])=>[K.short(k.pathName),n]));
 process.exit(0);
}
const w=K.writeBlueprint(bp,root+path+'issue/',name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
const check=K.checkReferences(copy.objects);
assert.deepEqual(check.errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const list=copy.objects.filter(o=>o.transform);
for(const t of copy.objects)for(const s of t.properties?.mInventoryStacks?.values??[])assert(!s.properties.Item.value.itemReference.pathName);
const members=kit.members.map(m=>({...m,p:world(K.mul(m.p,100)),q:world(K.mul(m.q,100))}));

assert.equal(check.stats.conveyorLinks,36);
assert.equal(check.stats.wires,10);
const roots=list.map(o=>({kind:cls(o),xyz:world(K.tr(o))}));
const data={name,bp:path+'issue/'+name,modelOrigin:origin,origin:origin,yaw,entities:list.length,pads,members,roots,service,cost,links:check.stats,glass:glass.size};
fs.writeFileSync(root+'commission/works.json',JSON.stringify(data,null,1)+'\n');
console.log(name,list.length,cost,check.stats,service);
