// Current E1 production issue. Keep the startup stamp for historical receipts.
import * as K from '../planner/bp-kit.mjs';
import {fileURLToPath} from 'node:url';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/e1/',import.meta.url));
const read=n=>JSON.parse(fs.readFileSync(root+n+'.json'));
const opened=read('commission/Schematic_8-1_C'), saved=read('commission/e1-asbuilt');
const lit=read('commission/lit'), startup=read('commission/startup'),paths=read('../../recipe-paths');
assert.equal(opened.milestone,'Schematic_8-1_C');
assert.equal(saved.machines.length,3);
assert.equal(Object.keys(saved.freight).length,8);
const load=p=>K.loadBlueprint(root+p+'.sbp',root+p+'.sbpcfg');
const bp=load(lit.bp), orig=load(startup.bp);
const names=lit.machines.map(([key])=>key);
const machines=bp.objects.filter(v=>v.properties?.mCurrentRecipe);
const settings=[0.125,0.5,0.6667];
assert.deepEqual(names,machines.map(o=>K.short(o.properties.mCurrentRecipe.value.pathName)));
for (const [i,o] of machines.entries()){
 const key=names[i];
 const actor=saved.machines.find(m=>m.recipe===key);
 assert(actor && Math.hypot(...actor.at.map((q,j)=>q-lit.machines[i][1][j]))<.01);
 assert(paths[key]?.endsWith('.'+key));
 for (const f of ['mCurrentPotential','mPendingPotential']) assert(Math.abs(o.properties[f].value-settings[i])<.00001);
 o.properties.mCurrentRecipe.value.pathName=paths[key];
}
const labels=['RODS  0.5/MIN','MFG  0.5/MIN','ADS  0.5/MIN','AI LIMITER  IN','ACU  IN','STATOR  IN','SUPERCOMPUTER  IN','FRAMEWORK  IN','ADS  OUT','MFG  OUT'];
const signs=bp.objects.filter(o=>o.properties?.mPrefabTextElementSaveData);
assert.equal(signs.length,labels.length);
for(const [i,o] of signs.entries()){
 const fields=o.properties.mPrefabTextElementSaveData.values;
 fields[0].properties.Text.value=labels[i];
 fields[1].properties.Text.value='E1 '+(i<3?'AS-10'+(i+1):'ST-10'+(i-2));
}
for(const o of bp.objects)for(const s of o.properties?.mInventoryStacks?.values??[])assert(!s.properties.Item.value.itemReference.pathName);
const name='HUB-E1-Assembly',folder='production/F-E1/issue/';
bp.config.description='E1 fitted hall. ADS and MFG each 0.5/min. Replaces Startup on new sites. Requires Nuclear Power. Do not stack over Hamburg.';
K.fixStructSizes(bp.objects,bp.header.saveVersion);
K.writeBlueprint(bp,root+folder,name);
const copy=load(folder+name), check=K.checkReferences(copy.objects);
assert.deepEqual(check.errors,[]);
assert.equal(check.stats.conveyorLinks,140);
assert.deepEqual(copy.header.itemCosts,orig.header.itemCosts);
assert.deepEqual(copy.objects.filter(o=>o.transform).map(o=>[o.typePath,o.transform]),orig.objects.filter(o=>o.transform).map(o=>[o.typePath,o.transform]));
assert.equal(copy.objects.filter(o=>o.transform).length,474);
assert.deepEqual(copy.objects.filter(o=>o.properties?.mCurrentRecipe).map(o=>o.properties.mCurrentRecipe.value.pathName),names.map(k=>paths[k]));
const meta={...lit,name,bp:folder+name,anchor:startup.anchor,requires:opened.milestone,original:startup.name};
delete meta.hold;
fs.writeFileSync(root+'commission/fitted.json',JSON.stringify(meta,null,2)+'\n');
console.log(name,'474 entities, 140 links, three configured recipes, unchanged costs');
