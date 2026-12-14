// Issue the C5 process block at its surveyed floor and integrate the supports.
// The central opening in each high-level bay is a steel louver, not glazing.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/c5-sheets/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(root+k+'.json'));
const path='production/F-C5/',base=root+path+'bp/F-C5-Mk2-ASSEMBLED';
const full=K.loadBlueprint(base+'.sbp',base+'.sbpcfg');
assert(read('base-summary').pass);
assert.deepEqual(read('project').packages[0].footprint,{x0:1384,x1:1528,y0:-96,y1:-64,z:188});
const {deck}=read('commission/surface'),{hall}=read('commission/bearing');
assert(deck.length===333&&deck.every(p=>!p.hit));
const origin=[1456,-80,152],yaw=0,name='HUB-P1-C5-Works';
const world=p=>K.add(origin,K.mul(p,.01));
const kit=conveyorKit(root,origin,origin,0,1982300000);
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
for(const [i,{center:[x,y,z]}] of pads.entries()){
 const north=i%2===0;
 steel([x,y,z+2],[x,y,186.7],'column');
 steel([x,y,181],[x,y+(north?5:-5),186.7],'knee');
 if(x>1388)steel([x,y,182],[x-4,y,186],'knee');
 if(x<1524)steel([x,y,182],[x+4,y,186],'knee');
 if(north)steel([x,-96,186.7],[x,-64,186.7],'crosshead');
 if(y===-80||y===-88)steel([x,y,y===-80?170:178],[x,-95,186],'brace');
 if([1404,1436,1505].includes(x)){
   const [u,v,w]=pads[i+2].center;
   assert.equal(y,v);
   steel([x,y,z+2],[u,v,181],'brace');
   steel([u,v,w+2],[x,y,181],'brace');
 }
}
for(const y of [-92,-80,-68])steel([1384,y,186],[1528,y,186],'girder');
const cls=o=>K.short(o.typePath);
const entities=full.objects.filter(o=>o.transform);
const v=([x,y,z])=>({x,y,z});
const offset=[0,0,3600];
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
 const dir=(x===1384||x===1528)?[0,4,0]:[4,0,0];
 for(const dz of [1,2,3]){
   const p=[x,y,z+dz];
   steel(K.sub(p,dir),K.add(p,dir),'louver');
 }
}
assert.equal(glass.size,13);
const get=(kind,x,y)=>entities.find(o=>{
 const p=world(K.tr(o));return cls(o)==='Build_'+kind+'_C' && p[0]===x && p[1]===y;
});
const handle=e=>({e,c:Object.fromEntries(full.objects.filter(o=>o.parentEntityName===e.instanceName).map(o=>[K.short(o.instanceName),o]))});
const head=handle(get('PowerPoleMk1',1400.5,-65));
const lighting=entities.filter(o=>cls(o)==='Build_CeilingLight_C').map(handle);
assert.equal(lighting.length,8);
const position=h=>K.add(K.tr(h.e),lighting.includes(h)?[0,-600,-60]:[0,0,700]);
const wire=entities.find(o=>cls(o)==='Build_PowerLine_C');
const wires=[];
for(const branch of [[head,...lighting]]){
 for(let i=1;i<branch.length;i++){
  const [a,b]=branch.slice(i-1,i+1),[from,to]=[a,b].map(position);
  const e=K.jclone(wire);
  e.instanceName=e.instanceName.replace(/\d+$/,String(1982400000+wires.length));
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
const labels=[['CN-101..106','SHEET  60/MIN'],['SM-101..104','INGOT  120/MIN'],['ST-101   ORE','515  120/MIN'],['ST-102   SHEET','60/MIN   HM-1']];
assert.equal(signs.length,4);
for(const [i,o] of signs.entries()){
 const fields=o.properties.mPrefabTextElementSaveData.values;
 console.log('sign',world(K.tr(o)),fields.map(v=>v.properties.Text.value));
 fields.forEach((p,j)=>p.properties.Text.value=labels[i][j]??'');
}
const objects=[...full.objects.filter(o=>!glass.has(o.parentEntityName||o.instanceName)),...kit.objects,...wires];
K.emptyInventories({all:objects});
const bp=K.makeBlueprint(full,name,objects,[18,4,12],'C5 · Copper sheets 60/min. Connect ST-101 to 515. South-east power at 1526.5, -65.');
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
assert.equal(machines.length,6);
for(const m of machines)assert.equal(K.short(m.properties.mCurrentRecipe.value.pathName),'Recipe_CopperSheet_C');
const roots=list.map(o=>({kind:cls(o),xyz:world(K.tr(o))}));
const data={name,bp:path+'issue/'+name,origin,yaw,entities:list.length,pads,members:kit.members,roots,service:[1526.5,-65,195],modelOrigin:origin,cost,links:check.stats};
console.log(name,list.length,cost);
fs.writeFileSync(root+'commission/works.json',JSON.stringify(data,null,1)+'\n');
