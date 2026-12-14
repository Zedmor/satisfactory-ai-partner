// Treads between the 146 m service catwalk and the measured 147 m platform.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {fileURLToPath} from 'node:url';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/hm1-live/',import.meta.url));
const base=K.loadBlueprint(root+'HUB-Mk2-ASSEMBLED.sbp',root+'HUB-Mk2-ASSEMBLED.sbpcfg');
const lib=new K.TemplateLib(ROOT+'/downloads',['11103','10412','10013','10327','2475','2654','4047']);
const entity=base.objects.find(o=>K.short(o.typePath)==='Build_Beam_C');
const beam={cls:'Build_Beam_C',entity,comps:base.objects.filter(c=>c.parentEntityName===entity.instanceName)};
const fac=new K.Factory(1917700000),objs=[],spans=[];
const sill=process.argv.includes('--sill');
const name=sill?'HUB-PlatformSill':'HUB-PlatformSteps',origin=[1046,-807,sill?145:146];
// Native beam cross-section measures one metre. The bottom tread is inset
// into the deck, giving rises of 0.33, 0.33 and 0.36 m.
for(let i=0;i<(sill?1:4);i++)for(let j=0;j<(!sill&&i<2?2:1);j++){
 const y=sill?-805.76:-807.78+i*.39,z=sill?145.83:146.16+j*.36;
 const p=[1044.32,y,z];
 const h=fac.clone(beam,K.mul(K.sub(p,origin),100),K.quatYaw(0));
 delete h.e.properties.mBuildTimeStamp;
 h.e.properties.mLength.value=336;
 objs.push(...h.all);
 spans.push([p,[1047.68,y,z]]);
}
const bp=K.makeBlueprint(base,name,objs,[1,1,1],'HM-1 / service catwalk to elevated freight platform / north ascent');
bp.header.itemCosts=stampCost(objs,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objs,bp.header.saveVersion);
const w=K.writeBlueprint(bp,root+'issued',name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
assert.equal(copy.objects.length,objs.length);
const cost=Object.fromEntries(copy.header.itemCosts.map(([ref,n])=>[K.short(ref.pathName),n]));
assert.deepEqual(cost,{Desc_SteelPlate_C:sill?1:6});
fs.writeFileSync(root+(sill?'issued/platform-sill.json':'issued/platform-steps.json'),JSON.stringify({name,origin,anchor:sill?[1046,-806,145]:origin,spans,cost},null,2)+'\n');
console.log(name,cost);
