// N3 field utility. Native connection from outlet 42 to the hall, via three service platforms.
import * as K from '../planner/bp-kit.mjs';
import {stampCost,pieceCost} from '../planner/blueprint-cost.mjs';
import {setPipeSpline} from '../planner/pipe-spline.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/n3/',import.meta.url));
const p=JSON.parse(fs.readFileSync(root+'commission/gas-profile.json'));
assert.equal(p.ground.length,12);
assert.equal(p.zones.length,27);
assert.equal(p.deck.length,48);
assert([...p.zones,...p.deck].every(t=>t.hit===false));
const origin=[889.5,922.75,98],name='HUB-P1-N3-Header';
const {base,lib,add,small,pads,steel,objects,members}=conveyorKit(root,origin,origin,0,1987210000);
const deck=lib.get('Build_Foundation_Concrete_8x1_C',['10412','11103','10013']);
const tank=lib.get('Build_PipeStorageTank_C',['11708']);
const pipe=lib.get('Build_Pipeline_C',['10013'],o=>o.properties.mSplineData.values.length===2);
const units=p.centers.map(([x,y,z],i)=>{
 add(deck,[x,y,z-.5]);
 for(const [a,b,g,kind,ok]of p.ground.slice(4*i,4*i+4)){
  assert(ok&&kind==='LandscapeStreamingProxy'&&Math.hypot(x-a,y-b)<3.54);
  const center=[a,b,Math.max(100,Math.floor(g)-1)];
  assert(center[2]-2<g&&center[2]+2>g&&center[2]+2<=z-1.5);
  add(small,center);pads.push({center,ground:g});
  steel([a,b,center[2]+1.9],[a,b,z-1.1],'leg');
  steel([a,b,z-2.3],[a+(x-a)*.55,b,z-1.18],'knee');
 }
 for(const b of [y-2.5,y+2.5])steel([x-4,b,z-1.15],[x+4,b,z-1.15],'head');
 return add(tank,[x,y,z],K.quatYaw(p.angles[i]));
});
for(const [i,r]of p.runs.entries()){
 assert(r.probes.length===91&&r.probes.every(v=>!v.hit));
 const h=add(pipe,r.a);
 const D=K.mul(r.d,100),E=K.mul(r.e,100);
 setPipeSpline(h,{points:[{loc:[0,0,0],arrive:K.unit(D),leave:D},{loc:K.mul(K.sub(r.b,r.a),100),arrive:E,leave:K.unit(E)}]});
 const arc=pieceCost(h.e,h.cls).length;
 assert(arc<56&&Math.abs(arc-r.length)<.01);
 for(const [j,sign,t]of [[i,-1,r.a],[i+1,1,r.b]]){
  const q=K.add(p.centers[j],K.qrot(K.quatYaw(p.angles[j]),[0,2*sign,1.75]));
  assert(K.len(K.sub(t,q))<.001);
 }
 K.connect(units[i],'ConnectionAny1',h,'PipelineConnection0');
 K.connect(units[i+1],'ConnectionAny0',h,'PipelineConnection1');
}
assert(!units[0].c.ConnectionAny0.properties.mConnectedComponent?.value.pathName);
assert(!units[2].c.ConnectionAny1.properties.mConnectedComponent?.value.pathName);
K.emptyInventories({all:objects});
const bp=K.makeBlueprint(base,name,objects,[9,5,6],'N3 / 1,200 m³ nitrogen buffer train. Outlet 42 to west end. East end to N3. Preserve N2 on outlet 40.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(bp.objects,bp.header.saveVersion);
const path='production/F-N3/issue/';
const w=K.writeBlueprint(bp,root+path,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
const report=K.checkReferences(copy.objects);
assert.deepEqual(report.errors,[]);
assert.equal(report.stats.conveyorLinks,8);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
const roots=copy.objects.filter(o=>o.transform).map(o=>({kind:K.short(o.typePath),xyz:K.add(origin,K.mul(K.tr(o),.01))}));
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const data={name,bp:path+name,origin,yaw:0,entities:roots.length,roots,cost,pads,members};
fs.writeFileSync(root+'commission/gas-kit.json',JSON.stringify(data,null,1)+'\n');
console.log(name,roots.length,cost);
