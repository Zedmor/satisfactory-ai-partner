// One paid site assembly. The four Mk.2 hall tiles are the process design.
// Issue the assembled set with its steel platform and factory-connected gas riser.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost,pieceCost} from '../planner/blueprint-cost.mjs';
import {pipeSpline,setPipeSpline} from '../planner/pipe-spline.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/n2/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(root+k+'.json'));
const path='production/F-N2/',base=root+path+'bp/F-N2-Mk2-ASSEMBLED';
const full=K.loadBlueprint(base+'.sbp',base+'.sbpcfg');
assert(read('base-summary').pass);
assert.deepEqual(read('project').packages[0].footprint,{x0:860,x1:932,y0:944,y1:984,z:120});
const layout=read(path+'layout');
assert.equal(layout.facility.fieldYaw,180);
const {ground,probes,hits}=read('commission/check-896-964-120');
assert.equal(hits.length,0);
assert.equal(probes.length,180);
assert(ground.length===10&&ground.every(p=>p[4] && p[3]==='LandscapeStreamingProxy'));
const origin=[896,968,92],yaw=180,name='HUB-P1-N2-Works';
const v=([x,y,z])=>({x,y,z});
const local=([x,y,z])=>[896-x,968-y,z-92];
const cm=p=>K.mul(local(p),100);
const world=([x,y,z])=>[896-x/100,968-y/100,92+z/100];
const kit=conveyorKit(root,[0,0,0],[0,0,0],0,1984500000);
const {lib,small,add,steel}=kit;
const member=(p,q,role)=>steel(local(p),local(q),role);
const pads=[];
for(const [x,y,z] of ground){
 const center=[x,y,Math.floor(z)-1],ankle=center[2]+2;
 add(small,local(center));pads.push({center,ground:z,small:true});
 member([x,y,ankle],[x,y,118.7],'column');
 member([x,y,113],[x,y+(y===980?-5:5),118.7],'knee');
 if(x<928)member([x,y,113],[x+5,y,118],'knee');
 if(x>864)member([x,y,113],[x-5,y,118],'knee');
 if(x===864||x===912){
   const next=ground.find(p=>p[0]===x+16&&p[1]===y);
   member([x,y,ankle],[x+16,y,112],'brace');
   member([x+16,y,Math.floor(next[2])+1],[x,y,112],'brace');
 }
 if(y===948)member([x,944,118.7],[x,984,118.7],'crosshead');
}
for(const y of [948,964,980])member([860,y,118],[932,y,118],'girder');
const cls=o=>K.short(o.typePath);
const entities=full.objects.filter(o=>o.transform);
const shaft=read('commission/drop');
assert(shaft.probes.every(q=>!q.hit)&&shaft.probes.length>=40);
const {line}=shaft;
const offset=[0,400,2800];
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
const inlet=handle(get('PipeStorageTank',882,974.5));
assert(!inlet.c.ConnectionAny1.properties.mConnectedComponent?.value.pathName);
const pipe=lib.get('Build_Pipeline_C',['10013'],o=>o.properties.mSplineData.values.length===2);
const stem=add(pipe,local(line[0]));
setPipeSpline(stem,pipeSpline(line.map(p=>K.sub(cm(p),cm(line[0])))));
const length=pieceCost(stem.e,cls(stem.e)).length;
assert(length<56 && length>39);
K.connect(inlet,'ConnectionAny1',stem,'PipelineConnection0');
assert(!stem.c.PipelineConnection1.properties.mConnectedComponent?.value.pathName);
for (const z of [106,112,118]) member([880,980,z-2],[881.3,985.4,z],'pipe bracket');
member([864,980,103],[867,986,103.4],'pipe bracket');
member([880,980,103],[879,986,103.4],'pipe bracket');
console.log('drop',length);
const service=[863,945,120];
const pole=add(lib.get('Build_PowerPoleMk1_C',['10013']),local(service));
const head=handle(get('PowerPoleMk1',930.5,945));
const lighting=entities.filter(o=>cls(o)==='Build_CeilingLight_C').map(handle);
const position=h=>K.add(K.tr(h.e),lighting.includes(h)?[0,-600,-60]:[0,0,700]);
const wire=entities.find(o=>cls(o)==='Build_PowerLine_C');
const wires=[];
for(const branch of [[pole,head],[head,...lighting]]){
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
const labels=[['BL-101   FUSED FRAME','1/MIN   N2'],['101   ALUMINUM CASING','50/MIN   SOUTH'],['102   HEAVY FRAME','1/MIN   HM-1'],['103 + 104   NITROGEN','25/MIN   N1'],['105   FUSED FRAME','1/MIN   HUB']];
assert.equal(signs.length,5);
for(const [i,o] of signs.entries()){
 const fields=o.properties.mPrefabTextElementSaveData.values;
 console.log('sign',world(K.tr(o)),fields.map(v=>v.properties.Text.value));
 fields.forEach((p,j)=>p.properties.Text.value=labels[i][j]??'');
}
const glass=new Set(entities.filter(o=>cls(o)==='Build_Wall_Concrete_8x4_Window_01_C').map(o=>o.instanceName));
const objects=[...full.objects.filter(o=>!glass.has(o.parentEntityName||o.instanceName)),...kit.objects,...wires];
K.emptyInventories({all:objects});
const bp=K.makeBlueprint(full,name,objects,[9,6,11],'N2 · South nitrogen works. 1 fused frame/min. Connect the N1 outlet 40 with a native pipe. Glazing deferred.');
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
const blender=list.find(o=>cls(o)==='Build_Blender_C');
assert.equal(K.short(blender.properties.mCurrentRecipe.value.pathName),'Recipe_FusedModularFrame_C');
assert(Math.abs(blender.properties.mPendingPotential.value-2/3)<.0001);
const members=kit.members.map(m=>({...m,p:world(K.mul(m.p,100)),q:world(K.mul(m.q,100))}));
const roots=list.map(o=>({kind:cls(o),xyz:world(K.tr(o))}));
const data={name,bp:path+'issue/'+name,origin,yaw,entities:list.length,pads,members,roots,service,cost,links:check.stats,
 line,length,glass:glass.size};
console.log(name,list.length,cost,check.stats);
fs.writeFileSync(root+'commission/works.json',JSON.stringify(data,null,1)+'\n');
