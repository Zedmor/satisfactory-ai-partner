// East oil. Split the long approach at a buffer with two native fluid sockets.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/o2b/commission/',import.meta.url));
const load=p=>K.loadBlueprint(root+p+'.sbp',root+p+'.sbpcfg');
const read=k=>JSON.parse(fs.readFileSync(root+k+'.json'));
const base=load('HUB-O2B-Process'),name='HUB-O2B-Riser',origin=[1734,-884,10];
const factory=new K.Factory(1963800000),objects=[];
const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327']);
const survey=read('riser-bearing');
assert.equal(survey.length,9);
assert(survey.every(s=>s.resolved&&s.kind==='LandscapeStreamingProxy'&&s.z>10&&s.z<14));
assert(survey[4].x===origin[0]&&survey[4].y===origin[1]);
const cls='Build_PipeStorageTank_C';
const entity=base.objects.find(o=>K.short(o.typePath)===cls);
const comps=base.objects.filter(o=>o.parentEntityName===entity.instanceName);
const foot=lib.get('Build_Foundation_Concrete_8x4_C',['10412']);
for(const [tpl,z] of [[foot,2],[foot,6],[{entity,comps,cls},8]]){
 const h=factory.clone(tpl,[0,0,z*100],K.quatYaw(0));
 for(const o of h.all){
  delete o.properties.mBuildTimeStamp;
  assert(!o.properties.mConnectedComponent);
 }
 objects.push(...h.all);
}
const bp=K.makeBlueprint(base,name,objects,[1,1,2],'O2B / East oil. Intermediate buffer at +18 m. Connect both sockets using the pipeline gun.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
K.writeBlueprint(bp,root,name);
const copy=load(name);
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.equal(copy.objects.filter(o=>o.transform).length,3);
assert.deepEqual(bp.header.itemCosts,copy.header.itemCosts);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
fs.writeFileSync(root+'riser.json',JSON.stringify({name,origin,yaw:0,cost},null,1)+'\n');
console.log(name,cost);
