// Compact shipping buffers. Input faces are fixed by the existing belt ends.
// No dispatch outlets. These buffers may send only to the HM-1 receiving dock.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import assert from 'node:assert/strict';
import fs from 'node:fs';
const root=ROOT+'/tools/planner/runs/hm1-live/',out=root+'overflow/';
const base=K.loadBlueprint(root+'HUB-Mk2-ASSEMBLED.sbp',root+'HUB-Mk2-ASSEMBLED.sbpcfg');
const lib=new K.TemplateLib(ROOT+'/downloads',['10013','10327','11709','2654','4047']);
const f=new K.Factory(1955900000);
for(const [i,x,y,z,heading] of [[2,587.8751716,-668.694256,113.8067676,-10],[1,552.125059,-804.199564,102.160127,-15],[3,574,-603,117,-90]]){
 const name='HUB-Return-'+i+'A';
 const bearing=80;
 const h=f.clone(lib.get('Build_StorageContainerMk1_C',['11709']),[0,0,0],K.quatYaw(heading+90-bearing));
 K.emptyInventories(h);
 delete h.e.properties.mBuildTimeStamp;
 const bp=K.makeBlueprint(base,name,h.all,[2,2,2],'HM-1 overflow collection point '+i+'. Automatic dispatch to central receiving.');
 bp.header.itemCosts=stampCost(h.all,loadGameData().gameData.buildings,lib);
 K.fixStructSizes(h.all,bp.header.saveVersion);
 const files=K.writeBlueprint(bp,out,name);
 const check=K.loadBlueprint(files.sbp,files.cfg,name);
 assert.deepEqual(K.checkReferences(check.objects).errors,[]);
 assert.deepEqual(check.header.itemCosts,bp.header.itemCosts);
 const delta=K.rot2(heading,[4,0]);
 const pose=[x-delta[0],y-delta[1],z-1,bearing];
 const cost=Object.fromEntries(check.header.itemCosts.map(([v,q])=>[K.short(v.pathName),q]));
 fs.writeFileSync(out+name+'.json',JSON.stringify({name,pose,cost,input:[x,y,z]},null,2));
 console.log(name,pose,cost);
}
