// O2B. Extend the validated four-refinery stamp with two independent fuel drops.
// Local X points south, Y west. Connections are internal to the native blueprint.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/o2b/commission/',import.meta.url));
const load=p=>K.loadBlueprint(root+p+'.sbp',root+p+'.sbpcfg');
const read=k=>JSON.parse(fs.readFileSync(root+k+'.json'));
const base=load('../../o2/production/F-O2/issue/HUB-O2-Process');
const kit=load('../../o2/commission/design/HUB-O2-G4');
const orig=read('../../o2/commission/design/layout');
const name='HUB-O2B-Process',origin=[1708,-864,18];
const factory=new K.Factory(1963600000),objects=base.objects.slice();
const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327']);
const template=(bp,cls,where=()=>true)=>{
 const entity=bp.objects.find(o=>K.short(o.typePath)===cls&&where(o));
 const comps=bp.objects.filter(o=>o.parentEntityName===entity.instanceName);
 return {entity,cls,comps};
};
const handle=({entity,comps})=>({e:entity,c:Object.fromEntries(comps.map(o=>[K.short(o.instanceName),o]))});
function add(t,p,yaw=0){
 const h=factory.clone(t,p,K.quatYaw(yaw));
 K.emptyInventories(h);
 for(const o of h.all)delete o.properties.mBuildTimeStamp;
 objects.push(...h.all);
 return h;
}
const xyz=([x,y,z])=>({x,y,z});
const world=([x,y,z])=>[origin[0]-y/100,origin[1]+x/100,origin[2]+z/100];
function span(one,two,from,to){
 const a=one.c[K.powerComp(one)],b=two.c[K.powerComp(two)];
 const {e}=add(template(kit,'Build_PowerLine_C'),to);
 e.specialProperties.source=K.objRef(a.instanceName);e.specialProperties.target=K.objRef(b.instanceName);
 const wire=e.properties.mWireInstances.values[0].properties;
 wire.Locations[0].value=xyz(from);wire.Locations[1].value=xyz(to);
 wire.CachedRelativeLocations[0].value=xyz(K.sub(from,to));wire.CachedRelativeLocations[1].value=xyz([0,0,0]);
 e.properties.mCachedLength.value=K.len(K.sub(to,from));
 K.addWire(a,e.instanceName);K.addWire(b,e.instanceName);
 assert(a.properties.mWires.values.length<=4&&b.properties.mWires.values.length<=4);
}
const pipe=template(base,'Build_Pipeline_C',o=>o.properties.mSplineData.values.length===2);
const generator=template(kit,'Build_GeneratorFuel_C');
const pole=template(kit,'Build_PowerPoleMk1_C');
let previous=handle(template(base,'Build_PowerPoleMk1_C',o=>K.tr(o)[0]===500));
let post=[500,1900,700];
const sets=[];
for(const x of [3300,5500]){
 const tank=handle(template(base,'Build_PipeStorageTank_C',o=>K.tr(o)[0]===x));
 assert(!tank.c.ConnectionAny0.properties.mConnectedComponent);
 const pos=[x,(524-orig.gen[0])*100,0],via=[x,1800,0];
 const gen=add(generator,pos),mast=add(pole,via);
 for(const key of ['mPendingPotential','mCurrentPotential'])gen.e.properties[key]=K.floatProp(key,2/3);
 const from=[x,-1000,175],to=[x,-200,175];
 assert(Math.abs(pos[1]-to[1]-(orig.inlet[0]-orig.gen[0])*100)<.001);
 const spool=add(pipe,from);
 const [a,b]=spool.e.properties.mSplineData.values.map(v=>v.properties);
 for(const [o,y,t1,t2] of [[a,0,1,400],[b,800,400,1]]){
  o.Location.value=xyz([0,y,0]);o.ArriveTangent.value=xyz([0,t1,0]);o.LeaveTangent.value=xyz([0,t2,0]);
 }
 K.connect(tank,'ConnectionAny0',spool,'PipelineConnection0');
 K.connect(spool,'PipelineConnection1',gen,'FGPipeConnectionFactory');
 const top=K.add(via,[0,0,700]);
 const plug=K.add(pos,[0,(orig.gen[0]-orig.power[1][0])*100,(orig.power[1][2]-136)*100]);
 span(previous,mast,post,top);span(mast,gen,top,plug);
 post=top;previous=mast;
 sets.push({at:world(pos),mast:world(via),clock:2/3,tie:world(from),inlet:world(to)});
 // The conveyor turns at X=22 m. Leave one metre from the first generator.
 assert(x-1000>=2300 && pos[1]+1000<via[1]-100 && x+1000<=6800);
}
for(const o of objects)for(const v of o.properties?.mInventoryStacks?.values??[])assert(!v.properties.Item.value.itemReference.pathName);
const bp=K.makeBlueprint(base,name,objects,[17,5,5],'O2B / Node 444. Four plastic lines, two 166.7 MW sets. Verify feeder and oil before startup.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
K.writeBlueprint(bp,root,name);
const copy=load(name),proof=K.checkReferences(copy.objects);
assert.deepEqual(proof.errors,[]);
assert.equal(proof.stats.conveyorLinks,164);assert.equal(proof.stats.wires,24);
const parts=copy.objects.filter(o=>o.transform);
assert.equal(parts.length,103);
const machines=parts.filter(o=>K.short(o.typePath)==='Build_OilRefinery_C').map(o=>({at:world(K.tr(o)),recipe:K.short(o.properties.mCurrentRecipe.value.pathName),clock:o.properties.mCurrentPotential?.value??1}));
assert.equal(machines.filter(x=>x.recipe==='Recipe_Plastic_C'&&x.clock===1).length,4);
assert.equal(machines.filter(x=>x.recipe==='Recipe_ResidualFuel_C'&&Math.abs(x.clock-2/3)<.0001).length,1);
assert.deepEqual(bp.header.itemCosts,copy.header.itemCosts);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const report={name,origin,anchor:[1708,-865,18],yaw:90,cost,entities:parts.length,machines,sets,links:proof.stats,
 inlet:world([1600,-1400,175]),dispatch:world([2650,-850,0]),pole:world([-6650,1900,0])};
fs.writeFileSync(root+'process.json',JSON.stringify(report,null,1)+'\n');
console.log(cost,proof.stats);
