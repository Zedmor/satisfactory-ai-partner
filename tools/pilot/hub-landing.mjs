// Single-tile landing for in-place repairs. At yaw 0 the railing guards the east edge.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/hm1-live/',import.meta.url));
const base=K.loadBlueprint(root+'HUB-Mk2-ASSEMBLED.sbp',root+'HUB-Mk2-ASSEMBLED.sbpcfg');
const lib=new K.TemplateLib(ROOT+'/downloads',['11103','4047','10013','10327']);
const fac=new K.Factory(1917208000);
for(const [name,angle] of [['HUB-LandingWest',180],['HUB-LandingEast',0]]){
 const t=fac.clone(lib.get('Build_CatwalkT_C',['11103']),[0,0,0],K.quatYaw(angle));
 delete t.e.properties.mBuildTimeStamp;
 const bp=K.makeBlueprint(base,name,t.all,[1,1,1],'HM-1 / one 4 m landing with the guard facing '+(angle?'west':'east'));
 bp.header.itemCosts=stampCost(t.all,loadGameData().gameData.buildings,lib);
 K.fixStructSizes(t.all,bp.header.saveVersion);
 const w=K.writeBlueprint(bp,root+'issued',name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
 assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 assert.equal(copy.objects.length,t.all.length);
 const cost=Object.fromEntries(copy.header.itemCosts.map(([ref,n])=>[K.short(ref.pathName),n]));
 assert.deepEqual(cost,{Desc_IronRod_C:2,Desc_IronPlate_C:1});
 console.log(name,cost);
}
