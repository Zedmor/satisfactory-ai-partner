// Combine the R3 factory, bearings, terrace and west electrical return.
// Keep the surveyed R2 load-bearing roof and terminate all interior networks.
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
const root=fileURLToPath(new URL('../planner/runs/r3/',import.meta.url));
const read=s=>JSON.parse(fs.readFileSync(root+s+'.json'));
const path='production/F-R3/';
const load=s=>K.loadBlueprint(root+s+'.sbp',root+s+'.sbpcfg');
const full=load(path+'bp/F-R3-Mk2-ASSEMBLED');
const field=read('field'),survey=read('commission/clear');
assert(read('base-summary').pass);
for(const [k,n] of Object.entries({air:160,steel:28,walk:26,upper:8,west:1,roof:65,deck:10})){
 assert.equal(survey[k].length,n);
 assert(survey[k].every(c=>['roof','deck'].includes(k)?c.hit&&c.kind==='AbstractInstanceManager':!c.hit));
}
assert(read('commission/ledge')['157.5'].every(t=>!t.hit));
const origin=[742,-688,157],floor=[752,-688,176],name='HUB-P1-R3-Works';
const kit=conveyorKit(root,origin,origin,0,1987500000);
const {lib,add,steel}=kit;
const v=([x,y,z])=>({x,y,z});
const cls=o=>K.short(o.typePath),all=full.objects.filter(o=>o.transform);
const by=c=>all.filter(o=>cls(o)==='Build_'+c+'_C');
const template=(e,bp=full)=>({cls:cls(e),entity:e,comps:bp.objects.filter(o=>o.parentEntityName===e.instanceName)});
const offset=K.mul(K.sub(floor,origin),100);
const world=o=>K.add(origin,K.mul(K.tr(o),.01));
for(const e of all){
 e.transform.translation=v(K.add(K.tr(e),offset));
 if(cls(e)==='Build_PowerLine_C')for(const a of e.properties.mWireInstances.values[0].properties.Locations)
  a.value=v(K.add([a.value.x,a.value.y,a.value.z],offset));
}
for(const s of field.stamps.filter(t=>t.name.startsWith('HUB-R3-'))){
 const bp=load(s.file.slice(0,-4));
 for(const e of bp.objects.filter(o=>o.transform))
  add(template(e,bp),K.add(s.anchor,K.mul(K.tr(e),.01)),e.transform.rotation);
}
const panel=by('Wall_Concrete_8x4')[0];
for(const gate of by('Wall_Concrete_Gate_8x4'))if(world(gate)[0]!==792){
 assert.equal(gate.components.length,0);
 gate.typePath=panel.typePath;gate.properties=K.jclone(panel.properties);
}
assert.deepEqual(by('Wall_Concrete_Gate_8x4').map(world),[[792,-700,176]]);
const glass=new Set();
// Close ground-level port cutouts that no longer connect to field belts.
const panels=all.filter(o=>cls(o).startsWith('Build_Wall_'));
for(const [xs,ys,yaw] of [
 [Array.from({length:10},(_,i)=>716+i*8),[-704],-90],
 [Array.from({length:10},(_,i)=>716+i*8),[-672],90],
 [[712],[-700,-692,-684,-676],180],
 [[792],[-700,-692,-684,-676],0]]){
 for(const x of xs)for(const y of ys){
  const existing=z=>panels.find(o=>world(o).join()===[x,y,z].join());
  if(!existing(176))add(template(panel),[x,y,176],K.quatYaw(yaw));
  const o=existing(180);
  if(o&&cls(o)==='Build_Wall_Concrete_8x4_C')continue;
  if(o){assert.equal(o.components.length,0);glass.add(o.instanceName)}
  const dir=(x===712||x===792)?[0,4,0]:[4,0,0];
  for(const z of (x===712&&y===-676?[181,182]:[181,182,183])){
   const p=[x,y,z];steel(K.sub(p,dir),K.add(p,dir),'louver');
  }
 }
}
assert.equal(glass.size,13);
const shelf=[684,-676,157.5];
add(template(by('Foundation_Concrete_8x1')[0]),shelf);
for(const y of [-679,-673])steel([687.75,y,152],[681,y,156.92],'bracket');
const poles=by('PowerPoleMk1'),lights=by('CeilingLight');
assert.deepEqual(world(poles[0]),[713.5,-673,176]);
const relay=[[682,-677,158],[691.5,-677,171]].map(p=>add(template(poles[0]),p).e);
const socket=o=>K.add(K.tr(o),lights.includes(o)?[0,-600,-60]:[0,0,700]);
const port=o=>[...full.objects,...kit.objects].find(p=>p.instanceName===o.instanceName+'.PowerConnection');
const wires=[];
for(const branch of [[...relay,poles[0]],[poles.at(-1),...lights]]){
 for(let i=1;i<branch.length;i++){
  const [a,b]=branch.slice(i-1,i+1),from=socket(a),to=socket(b);
  const e=K.jclone(by('PowerLine')[0]);
  e.instanceName=e.instanceName.replace(/\d+$/,String(1987600000+wires.length));
  e.transform.translation=v(to);
  const p=port(a),q=port(b);
  e.specialProperties.source=K.objRef(p.instanceName);e.specialProperties.target=K.objRef(q.instanceName);
  const w=e.properties.mWireInstances.values[0].properties;
  w.Locations[0].value=v(from);w.Locations[1].value=v(to);
  w.CachedRelativeLocations[0].value=v(K.sub(from,to));w.CachedRelativeLocations[1].value=v([0,0,0]);
  e.properties.mCachedLength.value=K.len(K.sub(to,from));
  assert(e.properties.mCachedLength.value<5000);
  K.addWire(p,e.instanceName);K.addWire(q,e.instanceName);
  assert(p.properties.mWires.values.length<=4&&q.properties.mWires.values.length<=4);
  wires.push(e);
 }
}
const signs=by('StandaloneWidgetSign_SmallVeryWide');
const labels=[['R3  /  CIRCUIT BOARD','20/MIN   AS 101-103'],['ST-101  SHEET','40/MIN'],['ST-102  PLASTIC','80/MIN'],['ST-103  BOARDS','20/MIN   R2']];
assert.equal(signs.length,labels.length);
signs.forEach((s,i)=>s.properties.mPrefabTextElementSaveData.values.forEach((v,j)=>v.properties.Text.value=labels[i][j]));
const objects=[...full.objects.filter(o=>!glass.has(o.parentEntityName||o.instanceName)),...kit.objects,...wires];
K.emptyInventories({all:objects});
const bp=K.makeBlueprint(full,name,objects,[16,4,8],'R3 rooftop. 20 circuit boards/min. Three assemblers. East stair from R2. West supply via R2 pole.');
const prices={...loadGameData().gameData.buildings};
if(!prices.Build_CatwalkRamp_C?.buildCost?.length)prices.Build_CatwalkRamp_C=prices.Build_CatwalkStraight_C;
bp.header.itemCosts=stampCost(objects,prices,{loaded:[...lib.loaded,'8371','11161'],bps:lib.bps});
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
const machines=list.filter(o=>cls(o)==='Build_AssemblerMk1_C');
assert.deepEqual(machines.map(world),field.machines.map(m=>m.at));
assert.deepEqual(by('StorageContainerMk2').map(world),field.bins);
for(const m of machines){
 assert.equal(K.short(m.properties.mCurrentRecipe.value.pathName),'Recipe_CircuitBoard_C');
 assert(Math.abs(m.properties.mPendingPotential.value-8/9)<.0001);
}
const roots=list.map(o=>({kind:cls(o),xyz:world(o)}));
const route=[field.route[0],...relay.map(p=>K.add(world(p),[0,0,7])),field.route.at(-1)];
const members=[...kit.members,...field.blocks.map(({a,b,role})=>({p:a,q:b,role}))];
const data={name,bp:path+'issue/'+name,origin,yaw:0,entities:list.length,pads:[],members,roots,route,shelf,source:'Build_PowerPoleMk1_C_2146348435',cost,links:check.stats};
console.log(name,list.length,cost,check.stats);
fs.writeFileSync(root+'commission/works.json',JSON.stringify(data,null,1)+'\n');
