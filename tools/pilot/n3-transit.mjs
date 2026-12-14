// H1 / direct personnel service. Metres in game axes. North terminal at the HUB.
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
import * as K from '../planner/bp-kit.mjs';
import {pipeSpline,setPipeSpline} from '../planner/pipe-spline.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost,pieceCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
const root=fileURLToPath(new URL('../planner/runs/n3/',import.meta.url));
const {piers,platform}=JSON.parse(fs.readFileSync(root+'commission/h1-ground.json'));
const {add:plus,sub,mul,len,unit}=K;
const name='HUB-P1-N3-Transit',origin=[724,20,60],yaw=0;
const {base,objects,lib,add,steel,small,members}=conveyorKit(root,origin,origin,0,1986400000);
const get=k=>lib.get('Build_'+k+'_C',['11423']);
const tube=get('PipeHyper'),entrance=get('PipeHyperStart'),ring=get('PipeHyperSupport');
const concrete=lib.get('Build_Foundation_Concrete_8x1_C',['10412','11103','10013']);
const pillar=lib.get('Build_PillarMiddle_C',['10299']);
const src=root+'production/F-N3/bp/F-N3-Mk2-ASSEMBLED';
const shell=K.loadBlueprint(src+'.sbp',src+'.sbpcfg');
const cls='Build_Wall_Concrete_8x4_C',entity=shell.objects.find(o=>K.short(o.typePath)===cls);
const wall={cls,entity,comps:shell.objects.filter(o=>o.parentEntityName===entity.instanceName)};
const A=[620.59,-831,95.75],B=[816,861.91,136.75];
const ports=[[622.5,-831,96.75],[816,860,137.75]];
const stations=piers.map(p=>[p.x,p.y,p.z]);
const shaft=[625.5,-831,180],end=[816,856,197];
const tangents=stations.map((p,i)=>unit(plus(unit(sub(p,stations[i-1]??[625.5,-831,205])),unit(sub(stations[i+1]??[816,856,213],p)))));
const lines=[],trace=[];
let prior=add(entrance,A,K.quatYaw(180)),port='PipeHyperStartConnection';
function segment(start,pts){
 const h=add(tube,start);
 const sp={points:pts.map(t=>({loc:mul(sub(t.p,start),100),arrive:mul(t.in??t.out,100),leave:mul(t.out??t.in,100)}))};
 setPipeSpline(h,sp);
 K.connect(prior,port,h,'PipeHyperConnection0');
 prior=h;port='PipeHyperConnection1';
 const cost=pieceCost(h.e,h.cls);
 assert(cost.length<99.95 && cost.length>2,String(cost.length));
 const points=[];
 for(let j=1;j<pts.length;j++){
  const a=pts[j-1],b=pts[j],m=a.out,n=b.in;
  const N=Math.ceil(len(sub(a.p,b.p))*1.6);
  for(let i=0;i<=N;i++){
   const t=i/N,u=t*t,v=t*u;
   const p=a.p.map((x,k)=>(2*v-3*u+1)*x+(v-2*u+t)*m[k]+(-2*v+3*u)*b.p[k]+(v-u)*n[k]);
   if(i===0&&trace.length)assert(len(sub(trace.at(-1),p))<1e-5);
   if(!i||i===N||i%4===0)points.push(p);
   if(!trace.length||i)trace.push(p);
  }
 }
 lines.push({start,end:pts.at(-1).p,points,length:cost.length,units:cost.multiplier});
}
function bend(path,r){
 const sp=pipeSpline(path.map(p=>mul(p,100)),r,4*Math.tan(Math.PI/8));
 return sp.points.map(t=>({p:mul(t.loc,.01),in:mul(t.arrive,.01),out:mul(t.leave,.01)}));
}
segment(ports[0],bend([ports[0],[625.5,-831,96.75],shaft],2.6));
const first=bend([shaft,[625.5,-831,205],stations[0]],10);
first.at(-1).in=mul(tangents[0],28);
segment(shaft,first);
for(let i=1;i<stations.length;i++){
 const a=stations[i-1],b=stations[i],d=len(sub(a,b));
 segment(a,[{p:a,out:mul(tangents[i-1],d)},{p:b,in:mul(tangents[i],d)}]);
}
const last=bend([stations.at(-1),[816,856,213],end],8);
last[0].out=mul(tangents.at(-1),28);
segment(stations.at(-1),last);
segment(end,bend([end,[816,856,137.75],ports[1]],3.65));
K.connect(prior,port,add(entrance,B,K.quatYaw(90)),'PipeHyperStartConnection');
const supports=[];
function tower(p,top){
 assert(p.clear&&p.points.length===5&&p.points.every(s=>s[4])&&p.hi-p.lo<2.8);
 const {x,y}=p;
 const pieces=Math.ceil((top-p.lo+.3)/4);
 const bottom=top-4*pieces;
 assert(bottom>=origin[2]&&bottom<p.lo);
 add(small,[x,y,bottom+2]);
 for(let i=1;i<pieces;i++)add(pillar,[x,y,bottom+2+4*i]);
 supports.push({x,y,bottom,top,ground:p.lo});
}
for(let i=0;i<piers.length;i++){
 const p=piers[i],z=p.z-1.75;
 tower(p,z);
 const t=tangents[i],a=unit(K.cross([0,0,1],t));
 // Saddle upright and tangent-aligned at the joint.
 add(ring,[p.x,p.y,z],K.quatYaw(K.ang(t)));
 const at=(q,k)=>plus([p.x,p.y,z+k],mul(a,q));
 steel(at(-2,-.25),at(2,-.25),'cap');
 for(const k of [-1,1])steel(at(k*.6,-2.25),at(k*1.95,-.25),'knee');
}
for(const p of platform)tower(p,134.5);
for(const y of [854,868])steel([812,y,134.7],[828,y,134.7],'header');
for(const x of [814,820,826])steel([x,852,134.9],[x,872,134.9],'floor');
for(const x of [816,824])for(const y of [856,864,872]){
 add(concrete,[x,y,135.5]);
 if(x!==816||y!==856)add(concrete,[x,y,144.5]);
}
for(const z of [136,140]){
 for(const x of [816,824])for(const y of [852,876])add(wall,[x,y,z],K.quatYaw(y===852?-90:90));
 for(const y of [856,864,872])add(wall,[812,y,z],K.quatYaw(180));
 add(wall,[828,856,z]);
 // Leave a side exit to the sliding gate at Y868. Avoid overlaying the hall facade.
}
// Narrow service standards in the two vertical shafts. Bands brace the pipe towards the mast.
for(const [x,y,z,d,off]of [[625.5,-829,94.55,199,[0,-1.33]],[814,856,136,205,[1.33,0]]]){
 steel([x,y,z],[x,y,d],'shaft');
 for(let h=z+5;h<d;h+=8)steel([x,y,h],[x+off[0],y+off[1],h],'clamp');
}
const bp=K.makeBlueprint(base,name,objects,[28,215,27],'H1 Hamburg HUB to N3 west gate. Two-way personnel service. Connect both end supplies before entry.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const path='production/F-N3/issue/';
const w=K.writeBlueprint(bp,root+path,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
const check=K.checkReferences(copy.objects);
assert.deepEqual(check.errors,[]);
assert.equal(check.stats.conveyorLinks,2*(lines.length+1));
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
const roots=copy.objects.filter(o=>o.transform).map(o=>({kind:K.short(o.typePath),xyz:plus(origin,mul(K.tr(o),.01))}));
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const units=lines.reduce((s,p)=>s+p.units,0),length=lines.reduce((s,p)=>s+p.length,0);
assert.equal(cost.Desc_CopperSheet_C,units);
assert.equal(cost.Desc_SteelPipe_C,units+20);
assert.equal(cost.Desc_Rotor_C,8);
const record={name,bp:path+name,origin,yaw,A,B,ports,stations,lines,trace,supports,members,roots,cost,units,length};
fs.writeFileSync(root+'commission/transit.json',JSON.stringify(record)+'\n');
console.log(name,lines.length,length,roots.length,cost);
