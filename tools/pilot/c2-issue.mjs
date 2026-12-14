// Two build orders for the same G4 layout. Preserve every machine and conveyor
// in the first order so the line can make the concrete for its enclosure.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {fileURLToPath} from 'node:url';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/c2/',import.meta.url));
const folder='production/F-C2/',f=root+folder+'bp/F-C2-Mk2-ASSEMBLED';
const full=K.loadBlueprint(f+'.sbp',f+'.sbpcfg');
const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327','2475','2654']);
const refs=JSON.parse(fs.readFileSync(root+'../../recipe-paths.json'));
const gd=loadGameData().gameData;
const all=new Map(),entities=full.objects.filter(o=>o.transform);
K.emptyInventories({all:full.objects});
const verified=JSON.parse(fs.readFileSync(root+'base-summary.json'));
assert(verified.pass);
assert.equal(JSON.parse(fs.readFileSync(root+folder+'layout.json')).facility.fieldYaw,-90);
const rot=([x,y,z])=>[844+y/100,-700-x/100,160+z/100];
for(const o of entities){
 const k=K.short(o.typePath),[x,y,z]=K.tr(o);
 const shell=/^Build_(Wall|SteelWall|CeilingLight|StandaloneWidgetSign)/.test(k)||
  (k.startsWith('Build_Foundation')&&z>0)||
  (k==='Build_Beam_C' && ![525,975].includes(y));
 all.set(o.instanceName,shell?'Shell':'Core');
}
for(const o of full.objects){
 const owner=o.parentEntityName||o.instanceName;
 assert(all.has(owner),owner);
 for(const s of o.properties?.mInventoryStacks?.values??[])assert(!s.properties.Item.value.itemReference.pathName);
}
const issued=[];
fs.mkdirSync(root+'commission',{recursive:true});
fs.mkdirSync(root+folder+'issue',{recursive:true});
for(const part of ['Core','Shell']){
 const name='HUB-C2-'+part;
 const objects=full.objects.filter(o=>all.get(o.parentEntityName||o.instanceName)===part);
 const bp=K.makeBlueprint(full,name,objects,[13,3,3],part==='Core'?'C2 production and racks. Centre 844, -700 at +160. Yaw -90.':'C2 enclosure and signage. Add lighting branches in field.');
 bp.header.itemCosts=stampCost(objects,gd.buildings,{loaded:[...Object.keys(lib.bps)],bps:lib.bps});
 K.fixStructSizes(objects,bp.header.saveVersion);
 const w=K.writeBlueprint(bp,root+folder+'issue/',name);
 const copy=K.loadBlueprint(w.sbp,w.cfg,name),check=K.checkReferences(copy.objects);
 assert.deepEqual(check.errors,[]);
 assert.equal(check.stats.conveyorLinks,part==='Core'?134:0);
 assert.equal(check.stats.wires,part==='Core'?18:0);
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 const machines=copy.objects.filter(o=>o.properties?.mCurrentRecipe).map(o=>{
  const ref=o.properties.mCurrentRecipe.value.pathName,k=K.short(ref);
  assert.equal(ref,refs[k]);return [k,rot(K.tr(o))];
 });
 const bins=copy.objects.filter(o=>o.transform&&K.short(o.typePath).includes('StorageContainer')).map(o=>rot(K.tr(o)));
 const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
 issued.push(...copy.objects.map(o=>o.instanceName));
 const meta={name,bp:folder+'issue/'+name,origin:[844,-700,160],anchor:[844,-700,160],yaw:-90,entities:copy.objects.filter(o=>o.transform).length,machines,bins,cost,links:check.stats};
 console.log(part,meta.entities,cost,machines);
 fs.writeFileSync(root+'commission/'+part.toLowerCase()+'.json',JSON.stringify(meta,null,2)+'\n');
}
assert.deepEqual(issued.sort(),full.objects.map(o=>o.instanceName).sort());
