// Extend the P1 arrival deck under the west locomotive on the curved approach.
// Metres in Unreal axes. Frame spans tie back to the two existing crossheads.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/l2-live/',import.meta.url));
const src=folder+'../hm1-live/HUB-Mk2-ASSEMBLED';
const base=K.loadBlueprint(src+'.sbp',src+'.sbpcfg');
const lib=new K.TemplateLib(ROOT+'/downloads',['4047','11103','10013','10327']);
const factory=new K.Factory(1962100000),name='HUB-P1-Landing';
const origin=[1268,584,180],objects=[],locations=[];
function stock(c){
 const entity=base.objects.find(o=>K.short(o.typePath)===c);
 return {entity,cls:c,comps:base.objects.filter(o=>o.parentEntityName===entity.instanceName)};
}
function add(t,p,yaw){
 const h=factory.clone(t,K.mul(K.sub(p,origin),100),K.quatYaw(yaw));
 delete h.e.properties.mBuildTimeStamp;
 objects.push(...h.all);
 locations.push({kind:t.cls,p,yaw});
 return h.e;
}
for(const x of [1260,1268])for(const y of [580,588])add(stock('Build_Foundation_Concrete_8x1_C'),[x,y,182.7],0);
for(const x of [1258,1262,1266,1270])for(const y of [577.25,592])
 add(lib.get('Build_Railing_01_C',['4047']),[x,y,183.2],90);
add(lib.get('Build_Railing_01_C',['4047']),[1256,590,183.2],0);
for(const [x,y,yaw,length] of [[1256,579,0,24],[1256,587,0,24],[1257,577,90,14],[1265,577,90,14]]){
 const h=add(stock('Build_Beam_C'),[x,y,yaw?181.7:180.9],yaw);
 h.properties.mLength.value=100*length;
 locations.at(-1).length=length;
}
const bp=K.makeBlueprint(base,name,objects,[3,3,1],'P1 only / western arrival landing for the second locomotive');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const w=K.writeBlueprint(bp,folder,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
assert.equal(copy.objects.length,objects.length);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
console.log(name,origin,cost);
fs.writeFileSync(folder+'landing.json',JSON.stringify({name,origin,locations,cost},null,1));
