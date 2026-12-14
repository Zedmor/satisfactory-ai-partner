// Issue the C4 process block at its surveyed floor and integrate the supports.
// The central opening in each high-level bay is a steel louver, not glazing.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/c4/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(root+k+'.json'));
const path='production/F-C4/',base=root+path+'bp/F-C4-Mk2-ASSEMBLED';
const full=K.loadBlueprint(base+'.sbp',base+'.sbpcfg');
assert(read('base-summary').pass);
assert.deepEqual(read('project').packages[0].footprint,{x0:576,x1:640,y0:-1124,y1:-1100,z:128});
assert.equal(read(path+'layout').facility.fieldYaw??0,0);
const {probes,hits}=read('commission/survey');
assert.equal(hits.length,0);
assert(probes.length===192&&probes.every(p=>!p.hit));
const {ground,post}=read('commission/posts');
assert(post.length===10&&post.every(p=>!p.hit));
const feeder=read('commission/west')[3];
assert(feeder.line.length===78&&feeder.line.every(p=>!p.hit));
assert.equal(feeder.k,'Build_PowerPoleMk1_C_2146222190');
const origin=[608,-1112,106],yaw=0,name='HUB-P1-C4-Works';
const world=p=>K.add(origin,K.mul(p,.01));
const kit=conveyorKit(root,origin,origin,0,1985200000);
const {lib,small,add,steel}=kit;
const pads=[],xx=[580,594,608,622,636];
for(const x of xx){
 for(const y of [-1118,-1106]){
  const g=ground.find(p=>p[0]===x&&p[1]===y);
  assert(g&&g[4]&&['LandscapeStreamingProxy','FGCliffActor'].includes(g[3]));
  const center=[x,y,Math.floor(g[2])-1],ankle=center[2]+2;
  assert(ankle>g[2]&&ankle<122);
  add(small,center);pads.push({center,ground:g[2],small:true});
  steel([x,y,ankle],[x,y,126.7],'column');
  steel([x,y,122],[x,y+(y===-1118?4:-4),126],'knee');
  if(x<636)steel([x,y,122],[x+4,y,126],'knee');
  if(x>580)steel([x,y,122],[x-4,y,126],'knee');
  if(x===580||x===608){
   const next=ground.find(p=>p[0]===x+14&&p[1]===y);
   steel([x,y,ankle],[x+14,y,124],'brace');
   steel([x+14,y,Math.floor(next[2])+1],[x,y,124],'brace');
  }
 }
 steel([x,-1124,126.7],[x,-1100,126.7],'crosshead');
}
for(const y of [-1118,-1106])steel([576,y,126],[640,y,126],'girder');
const cls=o=>K.short(o.typePath);
const entities=full.objects.filter(o=>o.transform);
const v=([x,y,z])=>({x,y,z});
const offset=[0,0,2200];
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
 const dir=(x===576||x===640)?[0,4,0]:[4,0,0];
 for(const dz of [1,2,3]){
   const p=[x,y,z+dz];
   steel(K.sub(p,dir),K.add(p,dir),'louver');
 }
}
assert.equal(glass.size,6);
const get=(kind,x,y)=>entities.find(o=>{
 const p=world(K.tr(o));return cls(o)==='Build_'+kind+'_C' && p[0]===x && p[1]===y;
});
const handle=e=>({e,c:Object.fromEntries(full.objects.filter(o=>o.parentEntityName===e.instanceName).map(o=>[K.short(o.instanceName),o]))});
const head=handle(get('PowerPoleMk1',606.5,-1101));
const lighting=entities.filter(o=>cls(o)==='Build_CeilingLight_C').map(handle);
assert.equal(lighting.length,1);
const position=h=>K.add(K.tr(h.e),lighting.includes(h)?[0,-600,-60]:[0,0,700]);
const wire=entities.find(o=>cls(o)==='Build_PowerLine_C');
const wires=[];
for(const branch of [[head,...lighting]]){
 for(let i=1;i<branch.length;i++){
  const [a,b]=branch.slice(i-1,i+1),[from,to]=[a,b].map(position);
  const e=K.jclone(wire);
  e.instanceName=e.instanceName.replace(/\d+$/,String(1985300000+wires.length));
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
const labels=[['CN-101..103','STEEL PIPE  60/MIN'],['ST-101   INGOTS','90/MIN  FOUNDRY'],['ST-102   PIPES','60/MIN  FRAMES']];
assert.equal(signs.length,3);
for(const [i,o] of signs.entries()){
 const fields=o.properties.mPrefabTextElementSaveData.values;
 console.log('sign',world(K.tr(o)),fields.map(v=>v.properties.Text.value));
 fields.forEach((p,j)=>p.properties.Text.value=labels[i][j]??'');
}
const objects=[...full.objects.filter(o=>!glass.has(o.parentEntityName||o.instanceName)),...kit.objects,...wires];
K.emptyInventories({all:objects});
const bp=K.makeBlueprint(full,name,objects,[8,4,9],'C4 · 60 steel pipe/min. Northwest steel works, ventilated facade. Connect southwest pole to circuit 8.');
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
assert.equal(machines.length,3);
for(const m of machines)assert.equal(K.short(m.properties.mCurrentRecipe.value.pathName),'Recipe_SteelPipe_C');
const roots=list.map(o=>({kind:cls(o),xyz:world(K.tr(o))}));
const data={name,bp:path+'issue/'+name,origin,yaw,entities:list.length,pads,members:kit.members,roots,service:feeder.b,source:feeder.k,cost,links:check.stats};
console.log(name,list.length,cost);
fs.writeFileSync(root+'commission/works.json',JSON.stringify(data,null,1)+'\n');
