// Paid north cooling hall. Use the surveyed feet and keep the two risers
// independent. Both outlets terminate below the deck for field connections.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost,pieceCost} from '../planner/blueprint-cost.mjs';
import {pipeSpline,setPipeSpline} from '../planner/pipe-spline.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/n3/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(root+k+'.json'));
const path='production/F-N3/',base=root+path+'bp/F-N3-Mk2-ASSEMBLED';
const full=K.loadBlueprint(base+'.sbp',base+'.sbpcfg');
assert(read('base-summary').pass);
assert.deepEqual(read('project').packages[0].footprint,{x0:828,x1:948,y0:864,y1:904,z:136});
const layout=read(path+'layout');
assert.equal(layout.facility.fieldYaw??0,0);
const {probes}=read('commission/N3-capsules-136');
const ground=read('commission/feet'),space=read('commission/frame-space');
assert(probes.length===300&&probes.every(p=>!p.hit));
assert(ground.length===16&&ground.every(p=>p[4]&&p[3]==='LandscapeStreamingProxy'));
assert(space.columns.length===16&&space.risers.length===34);
for(const p of [...space.columns,...space.risers])assert.equal(p.hit,false);
const origin=[888,880,92],yaw=0,name='HUB-P1-N3-Works';
const v=([x,y,z])=>({x,y,z});
const local=p=>K.sub(p,origin),cm=p=>K.mul(local(p),100);
const world=p=>K.add(origin,K.mul(p,.01));
const kit=conveyorKit(root,[0,0,0],[0,0,0],0,1984500000);
const {lib,small,add,steel}=kit;
const member=(p,q,role)=>steel(local(p),local(q),role);
const pads=[];
for(const [x,y,z] of ground){
 const center=[x,y,Math.floor(z)-1],ankle=center[2]+2;
 add(small,local(center));pads.push({center,ground:z,small:true});
 assert(space.columns.some(t=>t.x===x*100&&t.y===y*100));
 member([x,y,ankle],[x,y,134.7],'column');
 member([x,y,129],[x,y+(y===900?-5:5),134.7],'knee');
 if(x<944)member([x,y,129],[x+5,y,134],'knee');
 if(x>832)member([x,y,129],[x-5,y,134],'knee');
 if([832,880,928].includes(x)){
   const next=ground.find(p=>p[0]===x+16&&p[1]===y);
   member([x,y,ankle],[x+16,y,128],'brace');
   member([x+16,y,Math.floor(next[2])+1],[x,y,128],'brace');
 }
 if(y===868)member([x,864,134.7],[x,904,134.7],'crosshead');
}
for(const y of [868,884,900])member([828,y,134],[948,y,134],'girder');
const cls=o=>K.short(o.typePath);
const entities=full.objects.filter(o=>o.transform);
const offset=cm([888,884,136]);
for(const o of entities){
 o.transform.translation=v(K.add(K.tr(o),offset));
 if(cls(o)==='Build_PowerLine_C'){
   for(const x of o.properties.mWireInstances.values[0].properties.Locations)
    x.value=v(K.add([x.value.x,x.value.y,x.value.z],offset));
 }
}
const get=(kind,x,y)=>entities.find(o=>{
 const p=world(K.tr(o));return cls(o)==='Build_'+kind+'_C' && p[0]===x && p[1]===y;
});
const handle=e=>({e,c:Object.fromEntries(full.objects.filter(o=>o.parentEntityName===e.instanceName).map(o=>[K.short(o.instanceName),o]))});
const pipe=lib.get('Build_Pipeline_C',['10013'],o=>o.properties.mSplineData.values.length===2);
const risers=[];
for(const [x,tip,fluid] of [[913,[913,862,106.5],'nitrogen'],[930,[934,858,106.5],'water']]){
 const inlet=handle(get('IndustrialTank',x,878.5));
 assert(!inlet.c.ConnectionAny1.properties.mConnectedComponent?.value.pathName);
 const line=[[x,872.5,137.75],[x,858,137.75],[x,858,106.5],tip];
 const stem=add(pipe,local(line[0]));
 setPipeSpline(stem,pipeSpline(line.map(p=>K.sub(cm(p),cm(line[0]))),2));
 const length=pieceCost(stem.e,cls(stem.e)).length;
 assert(length<56 && length>45);
 K.connect(inlet,'ConnectionAny1',stem,'PipelineConnection0');
 assert(!stem.c.PipelineConnection1.properties.mConnectedComponent?.value.pathName);
 risers.push({line,length,fluid});
 const col=x===913?912:928;
 for(const z of [110,119,132]) member([col,868,z-2],[x,859,z],'pipe bracket');
}
const service=[946.5,903,136];
const head=handle(get('PowerPoleMk1',...service));
const lighting=entities.filter(o=>cls(o)==='Build_CeilingLight_C').map(handle).sort((a,b)=>K.tr(b.e)[0]-K.tr(a.e)[0]);
assert.equal(lighting.length,5);
const position=h=>K.add(K.tr(h.e),lighting.includes(h)?[0,-600,-60]:[0,0,700]);
const wire=entities.find(o=>cls(o)==='Build_PowerLine_C');
const wires=[];
for(const branch of [[head,...lighting]]){
 for(let i=1;i<branch.length;i++){
  const [a,b]=branch.slice(i-1,i+1),[from,to]=[a,b].map(position);
  const e=K.jclone(wire);
  e.instanceName=e.instanceName.replace(/\d+$/,String(1984700000+wires.length));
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
const labels=[['AS-101   HEAT SINK','4.8/MIN   N3'],['BL-101   COOLING','2.4/MIN   N3'],
 ['101   ALCLAD SHEET','24/MIN   P1'],['102   COPPER SHEET','14.4/MIN   HM-1'],
 ['103   NITROGEN','60 M3/MIN   N1'],['104   RUBBER','4.8/MIN   HM-1'],
 ['105   WATER','12 M3/MIN   N3'],['106   COOLING','2.4/MIN   OUT']];
assert.equal(signs.length,labels.length);
for(const [i,o] of signs.entries()){
 const fields=o.properties.mPrefabTextElementSaveData.values;
 if(i===4||i===6)o.transform.translation.x-=200;
 fields.forEach((p,j)=>p.properties.Text.value=labels[i][j]??'');
}
const glass=new Set(entities.filter(o=>cls(o)==='Build_Wall_Concrete_8x4_Window_01_C').map(o=>o.instanceName));
const objects=[...full.objects.filter(o=>!glass.has(o.parentEntityName||o.instanceName)),...kit.objects,...wires];
K.emptyInventories({all:objects});
const bp=K.makeBlueprint(full,name,objects,[15,6,16],'N3 · North cooling. 2.4 systems/min. Connect N1 outlet 42 and water 81, two pump stages. Glazing deferred.');
const gd=loadGameData().gameData;
const library={loaded:[...lib.loaded,'8371','11161','11708'],bps:lib.bps};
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
const blender=list.find(o=>cls(o)==='Build_Blender_C');
assert.equal(K.short(blender.properties.mCurrentRecipe.value.pathName),'Recipe_CoolingSystem_C');
assert(Math.abs(blender.properties.mPendingPotential.value-.4)<.0001);
const assembler=list.find(o=>cls(o)==='Build_AssemblerMk1_C');
assert.equal(K.short(assembler.properties.mCurrentRecipe.value.pathName),'Recipe_HeatSink_C');
assert(Math.abs(assembler.properties.mPendingPotential.value-.64)<.0001);
const members=kit.members.map(m=>({...m,p:world(K.mul(m.p,100)),q:world(K.mul(m.q,100))}));
const roots=list.map(o=>({kind:cls(o),xyz:world(K.tr(o))}));
// The gun recenters the 46 m span from Y858 to Y904.
const data={name,bp:path+'issue/'+name,modelOrigin:origin,origin:[888,881,92],yaw,entities:list.length,pads,members,roots,service,cost,links:check.stats,
 risers,glass:glass.size};
console.log(name,list.length,cost,check.stats);
fs.writeFileSync(root+'commission/works.json',JSON.stringify(data,null,1)+'\n');
