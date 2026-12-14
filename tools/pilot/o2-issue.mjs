// Separate the paid O2 deck, process line and finish work without breaking any connection.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {fileURLToPath} from 'node:url';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/o2/',import.meta.url));
const out='production/F-O2/issue/';
const read=k=>JSON.parse(fs.readFileSync(root+k+'.json'));
const load=p=>K.loadBlueprint(root+p+'.sbp',root+p+'.sbpcfg');
const base=load('production/F-O2/bp/F-O2-Mk2-ASSEMBLED');
const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327']);
const frame=read('commission/frame'),receipt=read('commission/placed-Frame');
assert.deepEqual(receipt.charged,frame.cost);
assert.equal(frame.name,receipt.stamp);
assert(read('base-summary').pass);
const world=o=>[524-K.tr(o)[1]/100,-228+K.tr(o)[0]/100,136+K.tr(o)[2]/100];
const deck=new Set(frame.slab.map(p=>p.join())),parts=new Map();
const units=base.objects.filter(o=>o.transform);
for(const e of units){
 const k=K.short(e.typePath),[x,y,z]=world(e);
 let group='Process';
 if(k==='Build_Foundation_Concrete_8x1_C'&&z===135.5){
   assert(deck.delete([x,y,z].join()));group='Frame';
 }else if(/^Build_(Wall|SteelWall|CeilingLight|StandaloneWidgetSign|Foundation)/.test(k)||
          (k==='Build_Beam_C'&&![539.75,542.75].includes(x))) group='Shell';
 parts.set(e.instanceName,group);
}
assert.equal(deck.size,0);
for(const o of base.objects){
 assert(parts.has(o.parentEntityName||o.instanceName));
 for(const s of o.properties?.mInventoryStacks?.values??[])assert(!s.properties.Item.value.itemReference.pathName);
}
const recipes=read('../../recipe-paths');
const prices=loadGameData().gameData.buildings;
for(const part of ['Process','Shell']){
 const name='HUB-O2-'+part;
 const objects=base.objects.filter(o=>parts.get(o.parentEntityName||o.instanceName)===part);
 const bp=K.makeBlueprint(base,name,objects,[17,5,5],'O2 / '+part+' / over installed deck at +136 m. Yaw 90.');
 bp.header.itemCosts=stampCost(objects,prices,lib);
 K.fixStructSizes(objects,bp.header.saveVersion);
 K.writeBlueprint(bp,root+out,name);
 const copy=load(out+name),check=K.checkReferences(copy.objects);
 assert.deepEqual(check.errors,[]);
 assert.equal(check.stats.conveyorLinks,part==='Process'?156:0);
 assert.equal(check.stats.wires,part==='Process'?16:0);
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
 const es=copy.objects.filter(o=>o.transform);
 const by=k=>es.filter(o=>K.short(o.typePath)==='Build_'+k+'_C');
 const machines=by('OilRefinery').map(o=>{
   const ref=o.properties.mCurrentRecipe.value.pathName,rec=K.short(ref);
   assert.equal(ref,recipes[rec]);
   const clock=o.properties.mPendingPotential?.value??1;
   assert.equal(clock,o.properties.mCurrentPotential?.value??1);
   return {at:world(o),rec,clock};
 });
 const tanks=by('PipeStorageTank').map(world);
 if(part==='Process'){
   assert.equal(machines.filter(m=>m.rec==='Recipe_Plastic_C'&&m.clock===1).length,4);
   assert.equal(machines.filter(m=>m.rec==='Recipe_ResidualFuel_C'&&Math.abs(m.clock-2/3)<.0001).length,1);
   assert.equal(tanks.length,5);
   assert.equal(by('Pipeline').length,34);
   assert.equal(by('PipelineJunction_Cross').length,9);
 }
 const meta={name,bp:out+name,origin:[524,-228,136],yaw:90,cost,entities:es.length,machines,tanks,links:check.stats};
 // The engine recentres the process-only stamp 4 m south in the yaw-90 preview.
 if(part==='Process')meta.anchor=[524,-232,136];
 fs.writeFileSync(root+'commission/'+part.toLowerCase()+'.json',JSON.stringify(meta,null,1)+'\n');
 console.log(name,es.length,cost);
}
