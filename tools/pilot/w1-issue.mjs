// The built frame supports the 240 m process block. Issue glazing separately.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {fileURLToPath} from 'node:url';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/w1/',import.meta.url));
const folder='production/F-W1/',f=root+folder+'bp/F-W1-Mk2-ASSEMBLED';
const full=K.loadBlueprint(f+'.sbp',f+'.sbpcfg');
const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327','2475','2654']);
const refs=JSON.parse(fs.readFileSync(root+'../../recipe-paths.json'));
const gd=loadGameData().gameData, origin=[1564,16,168];
// Feed each end from a free socket. Keep one socket on the south pole for the grid tie.
const bp=full, by=c=>bp.objects.filter(o=>K.short(o.typePath)==='Build_'+c+'_C');
const poles=by('PowerPoleMk1'),lights=by('CeilingLight'),wire=by('PowerLine')[0];
assert.equal(lights.length,10);
assert.equal(poles.length,11);
const branches=[[poles[0],...lights.slice(0,9)],[poles.at(-1),lights.at(-1)]];
const V=([x,y,z])=>({x,y,z});
const port=o=>bp.objects.find(p=>p.instanceName===o.instanceName+'.PowerConnection');
const socket=o=>K.add(K.tr(o),lights.includes(o)?[0,-600,-60]:[0,0,700]);
const wires=[];
for (const branch of branches)for(let i=1;i<branch.length;i++){
 const pair=branch.slice(i-1,i+1);
 const [a,b]=pair.map(port), [from,to]=pair.map(socket);
 const e=K.jclone(wire);
 assert.equal(e.components.length,0);
 e.instanceName=e.instanceName.replace(/\d+$/,String(1982400000+wires.length));
 e.transform.translation=V(to);
 e.specialProperties.source=K.objRef(a.instanceName);
 e.specialProperties.target=K.objRef(b.instanceName);
 const w=e.properties.mWireInstances.values[0].properties;
 w.Locations[0].value=V(from);w.Locations[1].value=V(to);
 w.CachedRelativeLocations[0].value=V(K.sub(from,to));w.CachedRelativeLocations[1].value=V([0,0,0]);
 e.properties.mCachedLength.value=K.len(K.sub(to,from));
 assert(e.properties.mCachedLength.value<=3600);
 K.addWire(a,e.instanceName);K.addWire(b,e.instanceName);
 wires.push(e);
}
bp.objects.splice(bp.objects.findIndex(o=>o.type!=='SaveEntity'),0,...wires);

const data={loaded:[...Object.keys(lib.bps)],bps:lib.bps};
const priced=stampCost(bp.objects,gd.buildings,data);
for (const [r,n] of bp.header.itemCosts) {
 const actual=priced.find(([t])=>t.pathName===r.pathName)[1];
 assert(K.short(r.pathName)==='Desc_Cable_C'?actual===n+30:actual===n);
}
bp.header.itemCosts=priced;
const labels=[['ST-101   COPPER ORE','120/MIN   FROM 513'],['ST-102   STEEL PIPE','15/MIN   FROM HM-1'],['ST-103   WIRING','5/MIN   TO CONTROL']];
by('StandaloneWidgetSign_SmallVeryWide').slice(-3).forEach((o,i)=>o.properties.mPrefabTextElementSaveData.values.forEach((v,j)=>v.properties.Text.value=labels[i][j]));
const entities=full.objects.filter(o=>o.transform);
K.emptyInventories({all:full.objects});
const read=p=>JSON.parse(fs.readFileSync(root+p+'.json'));
assert(read('base-summary').pass);
assert.equal(read(folder+'layout').facility.fieldYaw,90);
assert.deepEqual(read('project').packages[0].footprint,{x0:1544,x1:1584,y0:-104,y1:136,z:168});
const rot=([x,y,z])=>[1564-y/100,16+x/100,168+z/100];
const segment=new Map(entities.map(o=>[o.instanceName,K.short(o.typePath)==='Build_Wall_Concrete_8x4_Window_01_C'?'Glazing':'Hall']));
for(const o of full.objects){
 assert(segment.has(o.parentEntityName||o.instanceName));
 for(const s of o.properties?.mInventoryStacks?.values??[])assert(!s.properties.Item.value.itemReference.pathName);
}
const totals={},bills=[];
const amount=bp=>Object.fromEntries(bp.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
for(const part of ['Hall','Glazing']){
 const name='HUB-P1-W1-'+(part==='Hall'?'Works':part);
 const objects=full.objects.filter(o=>segment.get(o.parentEntityName||o.instanceName)===part);
 const bp=K.makeBlueprint(full,name,objects,[30,5,4],part==='Hall'?'W1 · 5 automated wiring/min. ST-101 ore, ST-102 pipe, ST-103 product. Fit glazing separately.':'W1 · Window panels. Use hall anchor and yaw 90.');
 bp.header.itemCosts=stampCost(objects,gd.buildings,{loaded:[...Object.keys(lib.bps)],bps:lib.bps});
 K.fixStructSizes(objects,bp.header.saveVersion);
 const w=K.writeBlueprint(bp,root+folder+'issue/',name);
 const copy=K.loadBlueprint(w.sbp,w.cfg,name),check=K.checkReferences(copy.objects);
 assert.deepEqual(check.errors,[]);
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 const machines=copy.objects.filter(o=>o.properties?.mCurrentRecipe).map(o=>{
  const ref=o.properties.mCurrentRecipe.value.pathName,k=K.short(ref);
  assert.equal(ref,refs[k]);return [k,rot(K.tr(o))];
 });
 const bins=copy.objects.filter(o=>o.transform&&K.short(o.typePath)==='Build_StorageContainerMk2_C').map(o=>rot(K.tr(o)));
 const cost=amount(copy);
 for(const [k,n]of Object.entries(cost))totals[k]=(totals[k]||0)+n;
 const meta={name,bp:folder+'issue/'+name,origin,anchor:origin,yaw:90,entities:copy.objects.filter(o=>o.transform).length,machines,bins,cost,links:check.stats};
 assert.equal(machines.length,part==='Hall'?19:0);
 bills.push(meta);
}
assert.deepEqual(totals,amount(full));
assert.equal(bills[0].entities+bills[1].entities,entities.length);
for(const [i,key]of ['hall','glazing'].entries()){
 const m=bills[i];
 console.log(m.name,m.entities,m.cost,m.links,m.bins);
 fs.writeFileSync(root+'commission/'+key+'.json',JSON.stringify(m,null,1)+'\n');
}
