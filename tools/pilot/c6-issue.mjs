// Issue the C6 process block at its surveyed floor and integrate the supports.
// The central opening in each high-level bay is a steel louver, not glazing.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/c6-powder/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(root+k+'.json'));
const path='production/F-C6/',base=root+path+'bp/F-C6-Mk2-ASSEMBLED';
const full=K.loadBlueprint(base+'.sbp',base+'.sbpcfg');
assert(read('base-summary').pass);
assert.deepEqual(read('project').packages[0].footprint,{x0:1356,x1:1484,y0:44,y1:68,z:176});
const deck=read('commission/west176'),{hall}=read('commission/bearing');
assert(deck.length===245&&deck.every(p=>!p.hit));
const origin=[1420,56,132],yaw=0,name='HUB-P1-C6-Startup';
const world=p=>K.add(origin,K.mul(p,.01));
const kit=conveyorKit(root,origin,origin,0,1984300000);
const {lib,small,add,steel}=kit;
assert.equal(hall.length,20);
const pads=hall.map(row=>{
 const [x,y,ground]=row[0];
 assert(row.length===5&&row.every(p=>p[4]&&p[3]==='LandscapeStreamingProxy'));
 const z=Math.floor(Math.max(...row.map(p=>p[2]))*4+.5)/4-1.65;
 assert(row.every(p=>p[2]>z-.01&&p[2]<z+2));
 const center=[x,y,z];
 add(small,center);
 return {center,ground,small:true};
});
// Leave an unobstructed conveyor corridor through the substructure
// at X 1461.5, Z 169. The second pier pair straddles a cliff shelf.
for(const [i,{center:[x,y,z]}] of pads.entries()){
 const north=i%2===0;
 steel([x,y,z+2],[x,y,174.7],'column');
 if(north)steel([x,44,174.7],[x,68,174.7],'crosshead');
 else if(x!==pads[i-1].center[0])steel([x,56,174.7],[x,68,174.7],'crosshead');
 for(const s of [-1,1]){
   const end=Math.min(68,Math.max(44,y+s*5));
   steel([x,y,169.5],[x,end,174.7],'knee');
   if(x+s*4>=1356&&x+s*4<=1484)steel([x,y,170.5],[x+s*4,y,174.7],'knee');
 }
 if([0,4,8,12,16].includes(Math.floor(i/2)*2)){
   const [u,v,w]=pads[i+2].center;
   steel([x,y,z+2],[u,v,170],'brace');
   steel([u,v,w+2],[x,y,170],'brace');
 }
}
for(const y of [48,56,64])steel([1356,y,174],[1484,y,174],'girder');
for(const {p,q} of kit.members){
 if(Math.min(p[2],q[2])<171)assert(Math.max(p[0],q[0])<1459||Math.min(p[0],q[0])>=1464);
}
const cls=o=>K.short(o.typePath);
const entities=full.objects.filter(o=>o.transform);
const v=([x,y,z])=>({x,y,z});
const offset=[0,0,4400];
for(const o of entities){
 o.transform.translation=v(K.add(K.tr(o),offset));
 if(cls(o)==='Build_PowerLine_C'){
   for(const x of o.properties.mWireInstances.values[0].properties.Locations)
    x.value=v(K.add([x.value.x,x.value.y,x.value.z],offset));
 }
}
const glass=new Set();
for(const o of entities.filter(o=>cls(o)==='Build_Wall_Concrete_8x4_Window_01_C')){
 glass.add(o.instanceName);
 const [x,y,z]=world(K.tr(o));
 const dir=(x===1356||x===1484)?[0,4,0]:[4,0,0];
 for(const dz of [1,2,3]){
   const p=[x,y,z+dz];
   steel(K.sub(p,dir),K.add(p,dir),'louver');
 }
}
assert.equal(glass.size,10);
const get=(kind,x,y)=>entities.find(o=>{
 const p=world(K.tr(o));return cls(o)==='Build_'+kind+'_C' && p[0]===x && p[1]===y;
});
const handle=e=>({e,c:Object.fromEntries(full.objects.filter(o=>o.parentEntityName===e.instanceName).map(o=>[K.short(o.instanceName),o]))});
const head=handle(get('PowerPoleMk1',1365.5,67));
const lighting=entities.filter(o=>cls(o)==='Build_CeilingLight_C').map(handle);
assert.equal(lighting.length,4);
lighting.forEach((h,i)=>h.e.transform.translation.x=-4800+3200*i);
const press=entities.find(o=>cls(o)==='Build_ConstructorMk1_C');
assert.equal(K.short(press.properties.mCurrentRecipe.value.pathName),'Recipe_CopperDust_C');
assert(Math.abs(press.properties.mPendingPotential.value-.8)<.001);
// The Constructor is issued unconfigured. A later fit requires the live unlock.
delete press.properties.mCurrentRecipe;
for(const key of ['InputInventory','OutputInventory']){
 const inv=full.objects.find(o=>o.instanceName===press.instanceName+'.'+key);
 for(const ref of inv.properties.mAllowedItemDescriptors.values)assert(!ref.pathName||ref.pathName==='/Script/FactoryGame.FGItemDescriptor');
}
const position=h=>K.add(K.tr(h.e),lighting.includes(h)?[0,-600,-60]:[0,0,700]);
const wire=entities.find(o=>cls(o)==='Build_PowerLine_C');
const wires=[];
for(const branch of [[head,...lighting]]){
 for(let i=1;i<branch.length;i++){
  const [a,b]=branch.slice(i-1,i+1),[from,to]=[a,b].map(position);
  const e=K.jclone(wire);
  e.instanceName=e.instanceName.replace(/\d+$/,String(1984400000+wires.length));
  e.transform.translation=v(to);
  const [p,q]=[a.c.PowerConnection,b.c.PowerConnection];
  e.specialProperties.source=K.objRef(p.instanceName);e.specialProperties.target=K.objRef(q.instanceName);
  const w=e.properties.mWireInstances.values[0].properties;
  w.Locations[0].value=v(from);w.Locations[1].value=v(to);
  w.CachedRelativeLocations[0].value=v(K.sub(from,to));w.CachedRelativeLocations[1].value=v([0,0,0]);
  e.properties.mCachedLength.value=K.len(K.sub(to,from));
  assert(e.properties.mCachedLength.value<8000);
  K.addWire(p,e.instanceName);K.addWire(q,e.instanceName);
  wires.push(e);
 }
}
const signs=entities.filter(o=>cls(o)==='Build_StandaloneWidgetSign_SmallVeryWide_C');
const labels=[['SM-101..108','INGOT 240/MIN'],['CN-101','POWDER 40/MIN'],['ST-101 ORE','514  240/MIN'],['ST-102 POWDER','20K ORDER']];
assert.equal(signs.length,4);
for(const [i,o] of signs.entries()){
 const fields=o.properties.mPrefabTextElementSaveData.values;
 console.log('sign',world(K.tr(o)),fields.map(v=>v.properties.Text.value));
 fields.forEach((p,j)=>p.properties.Text.value=labels[i][j]??'');
}
const objects=[...full.objects.filter(o=>!glass.has(o.parentEntityName||o.instanceName)),...kit.objects,...wires];
K.emptyInventories({all:objects});
const bp=K.makeBlueprint(full,name,objects,[16,3,14],'C6 · Eight smelters. Fit CN-101 after Particle Enrichment. Feed ST-101 from 514.');
const gd=loadGameData().gameData;
const library={loaded:[...lib.loaded,'8371','11161'],bps:lib.bps};
bp.header.itemCosts=stampCost(objects,gd.buildings,library);
K.fixStructSizes(bp.objects,bp.header.saveVersion);
const w=K.writeBlueprint(bp,root+path+'issue/',name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
const check=K.checkReferences(copy.objects);
assert.deepEqual(check.errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const list=copy.objects.filter(o=>o.transform);
for(const t of copy.objects){
 for(const s of t.properties?.mInventoryStacks?.values??[])assert(!s.properties.Item.value.itemReference.pathName);
}
const machines=list.filter(o=>cls(o)==='Build_ConstructorMk1_C');
assert.equal(machines.length,1);
assert(!JSON.stringify(copy.objects).includes('Recipe_CopperDust'));
assert(!machines[0].properties.mCurrentRecipe);
const smelters=list.filter(o=>cls(o)==='Build_SmelterMk1_C');
assert.equal(smelters.length,8);
for(const m of smelters)assert.equal(K.short(m.properties.mCurrentRecipe.value.pathName),'Recipe_IngotCopper_C');
const roots=list.map(o=>({kind:cls(o),xyz:world(K.tr(o))}));
const data={name,bp:path+'issue/'+name,origin:K.add(origin,[0,1,0]),yaw,entities:list.length,pads,members:kit.members,roots,service:[1482.5,67,183],modelOrigin:origin,cost,links:check.stats};
console.log(name,list.length,cost);
fs.writeFileSync(root+'commission/works.json',JSON.stringify(data,null,1)+'\n');
