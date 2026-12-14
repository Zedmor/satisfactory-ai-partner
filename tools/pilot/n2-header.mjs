// N1 satellite 40 to N2 ST-104. Native tank sockets at both ends for field piping.
// The second path leaves the original dry ST-103 connection available for inspection.
import * as K from '../planner/bp-kit.mjs';
import {stampCost,pieceCost} from '../planner/blueprint-cost.mjs';
import {pipeSpline,setPipeSpline} from '../planner/pipe-spline.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/n2/',import.meta.url));
const {line,ground,zone,probes}=JSON.parse(fs.readFileSync(root+'commission/header-stack2.json'));
assert(zone.length===2 && probes.length>=35 && [...zone,...probes].every(p=>p.hit===false));
assert(ground.length===4 && ground.every(p=>p[4] && p[3]==='LandscapeStreamingProxy'));
const origin=[879,990,96],name='HUB-P1-N2-Stack2';
const kit=conveyorKit(root,origin,origin,0,1985100000);
const {base,lib,add,small,pads,steel,objects,members}=kit;
const deck=lib.get('Build_Foundation_Concrete_8x1_C',['10412','11103','10013']);
const tank=lib.get('Build_PipeStorageTank_C',['11708']);
const pipe=lib.get('Build_Pipeline_C',['10013'],o=>o.properties.mSplineData.values.length===2);
const low=add(tank,[877,989,103],K.quatYaw(-90)),high=add(tank,[877,989,120],K.quatYaw(180));
add(deck,[877,989,102.5]);add(deck,[877,989,119.5]);
for(const [x,y,z] of ground){
 const center=[x,y,Math.floor(z)-1];
 add(small,center);pads.push({center,ground:z,small:true});
 const bottom=[x,y,center[2]+2];
 steel(bottom,[x,y,102],'base');
 steel([x,y,103],[x,y,118.7],'column');
 steel([x,y,115],[1754-x,y,118.7],'knee');
 steel([x,y,111],[x,1979.75-y,116],'brace');
}
for(const y of [987.75,992])steel([873,y,118.7],[881,y,118.7],'crosshead');
steel([880,992,111],[882.2,989,111],'bracket');
steel([880,987.75,116],[882.2,989,116],'bracket');
steel([880,992,114],[883,995,120.65],'brace');
steel([874,992,114],[877,995,120.65],'brace');
steel([877,995,120.65],[883,995,120.65],'pipe bridge');
const h=add(pipe,line[0]);
assert.deepEqual(line[0],[879,989,104.75]);
assert.deepEqual(line.at(-1),[877,991,121.75]);
setPipeSpline(h,pipeSpline(line.map(q=>K.mul(K.sub(q,line[0]),100))));
K.connect(low,'ConnectionAny0',h,'PipelineConnection0');
K.connect(high,'ConnectionAny1',h,'PipelineConnection1');
for(const [t,key] of [[low,'ConnectionAny1'],[high,'ConnectionAny0']]){
 assert(!t.c[key].properties.mConnectedComponent?.value.pathName);
}
const length=pieceCost(h.e,'Build_Pipeline_C').length;
assert(length<56&&length>30);
K.emptyInventories({all:objects});
const bp=K.makeBlueprint(base,name,objects,[2,2,9],'Satellite 40 / N2. Two 400 m³ gas buffers. Use native pipes for both closure joints.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(bp.objects,bp.header.saveVersion);
const path='production/F-N2/issue/';
const w=K.writeBlueprint(bp,root+path,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
const roots=copy.objects.filter(o=>o.transform).map(o=>({kind:K.short(o.typePath),xyz:K.add(origin,K.mul(K.tr(o),.01))}));
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const data={name,bp:path+name,origin,yaw:0,entities:roots.length,roots,cost,pads,members,line,length};
fs.writeFileSync(root+'commission/header.json',JSON.stringify(data,null,1)+'\n');
console.log(name,length,roots.length,cost);
