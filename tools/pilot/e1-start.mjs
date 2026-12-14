// Build the pre-Nuclear Power issue without fitting the two pending recipes.
import * as K from '../planner/bp-kit.mjs';
import {fileURLToPath} from 'node:url';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/e1/',import.meta.url));
const lit=JSON.parse(fs.readFileSync(root+'commission/lit.json'));
const bp=K.loadBlueprint(root+lit.bp+'.sbp',root+lit.bp+'.sbpcfg');
const machines=bp.objects.filter(o=>o.properties?.mCurrentRecipe);
assert.deepEqual(machines.map(o=>K.short(o.properties.mCurrentRecipe.value.pathName)),lit.machines.map(([k])=>k));
const name='HUB-E1-Startup',folder='production/F-E1/issue/';
assert.equal(lit.machines[2][0],'Recipe_SpaceElevatorPart_7_C');
const paths=JSON.parse(fs.readFileSync(root+'../../recipe-paths.json'));
const ref=lit.machines[2][0];
assert(paths[ref]?.endsWith('.'+ref));
machines[2].properties.mCurrentRecipe.value.pathName=paths[ref];
const recipes=await (await fetch('http://127.0.0.1:8080/getRecipes')).json();
assert(recipes.some(r=>r.ClassName===lit.machines[2][0] && r.Unlocked===true));
for(const o of machines.slice(0,2)){
 delete o.properties.mCurrentRecipe;
 for(const field of ['InputInventory','OutputInventory']){
  const inv=bp.objects.find(c=>c.instanceName===o.instanceName+'.'+field);
  for(const item of inv.properties.mAllowedItemDescriptors.values)assert(!item.pathName||item.pathName==='/Script/FactoryGame.FGItemDescriptor');
 }
}
for(const o of bp.objects)for(const s of o.properties?.mInventoryStacks?.values??[])assert(!s.properties.Item.value.itemReference.pathName);
bp.config.description='E1 startup. ADS at AS-103. AS-101 and AS-102 empty pending Nuclear Power. Feed SW pole.';
K.fixStructSizes(bp.objects,bp.header.saveVersion);
const w=K.writeBlueprint(bp,root+folder,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
const check=K.checkReferences(copy.objects);
console.log(check.stats);
assert.deepEqual(check.errors,[]);
assert.equal(check.stats.conveyorLinks,140);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
assert.equal(copy.objects.filter(o=>o.transform).length,lit.entities);
for(const [id] of lit.machines.slice(0,2))assert(!JSON.stringify(copy.objects).includes(id));
assert.deepEqual(copy.objects.filter(o=>o.properties?.mCurrentRecipe).map(o=>o.properties.mCurrentRecipe.value.pathName),[paths[ref]]);
const meta={...lit,name,bp:folder+name,machines:lit.machines.slice(2),deferred:lit.machines.slice(0,2),anchor:[748,-684,140]};
delete meta.hold;
meta.deferredUntil=lit.hold;
fs.writeFileSync(root+'commission/startup.json',JSON.stringify(meta,null,2)+'\n');
