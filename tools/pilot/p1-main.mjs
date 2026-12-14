// P1 fresh water main and high inspection walk. All surveyed coordinates in game metres.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/l2-live/',import.meta.url));
import {pipeSpline,setPipeSpline} from '../planner/pipe-spline.mjs';
const bearings=JSON.parse(fs.readFileSync(folder+'main-survey.json'));
const wx=JSON.parse(fs.readFileSync(folder+'wx101.json')).pipe.ports.FGPipeConnectionFactory;
const intake=[wx.x/100,wx.y/100,wx.z/100],end=[1248.5,524,133.75];
const deck=[[1242,494,148],[1338,474,104]];
const src=folder+'../hm1-live/HUB-Mk2-ASSEMBLED';
const base=K.loadBlueprint(src+'.sbp',src+'.sbpcfg');
const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327']);
const factory=new K.Factory(1968100000),name='HUB-P1-Main';
const origin=[1296,488,88],objects=[],pads=[],members=[],guards=[],path=[];
function stock(cls){
 const entity=base.objects.find(o=>K.short(o.typePath)===cls);
 return {cls,entity,comps:base.objects.filter(o=>o.parentEntityName===entity.instanceName)};
}
const beam=stock('Build_Beam_C'),foot=lib.get('Build_Foundation_Concrete_8x4_C',['10412']);
const local=p=>K.mul(K.sub(p,origin),100);
function add(t,p,rot=0){
 const h=factory.clone(t,local(p),typeof rot==='number'?K.quatYaw(rot):rot);
 delete h.e.properties.mBuildTimeStamp;
 objects.push(...h.all);
 return h;
}
function girder(a,b,role){
 const d=K.sub(b,a),n=Math.ceil(K.len(d)/31.98);
 const u=K.unit(d),v=K.unit(K.cross(Math.abs(u[2])>.99?[0,1,0]:[0,0,1],u));
 for(let i=0;i<n;i++){
  const p=K.add(a,K.mul(d,i/n)),q=K.add(a,K.mul(d,(i+1)/n));
  const {e}=add(beam,p,K.quatFromAxes(u,v));
  e.properties.mLength.value=100*K.len(d)/n;
  members.push({p,q,role});
 }
}
for(const [x,y,z] of deck)add(stock('Build_Foundation_Concrete_8x1_C'),[x,y,z-.5]);
function guard(x,y,z,yaw){
 guards.push({x,y,z,yaw});add(lib.get('Build_Railing_01_C',['4047']),[x,y,z],yaw);
}
for(const x of [1240,1244])for(const y of [490,498])guard(x,y,148,90);
for(const y of [492,496])guard(1238,y,148,0);
for(const [y1,y2] of [[490,492],[496,498]]){
 girder([1246,y1,149],[1246,y2,149],'return');
 girder([1246,y1+1,148],[1246,y1+1,149],'guard');
}
function step(kind,p,yaw){
 path.push({kind,p,yaw});add(lib.get('Build_Catwalk'+kind+'_C',['11103']),p,yaw);
}
step('Straight',[1300,514,132],-90);
for(let i=0;i<4;i++)step('Stairs',[1300,510-i*4,132+i*4],-90);
step('Corner',[1300,494,148],0);
for(let x=1296;x>=1248;x-=4)step('Straight',[x,494,148],0);
const tops=[147.2,147.2,147.2,135.2,146.5,132.5,132.5,102.5,132.5,132.5,132.5,96,96];
assert.equal(tops.length,bearings.length);
for(const [i,b] of bearings.entries()){
 const {x,y,ground}=b,z=Math.floor(ground);
 assert(b.valid&&ground>=90&&ground<110);
 pads.push({center:[x,y,z],ground});
 add(foot,[x,y,z]);
 const top=tops[i];
 girder([x,y,z+2],[x,y,top],'column');
 const arm=(dx,dy,h)=>girder([x-dx,y-dy,h],[x+dx,y+dy,h],'cap');
 if(i<3)arm(0,1.95,top+.15);
 else if(i===3)arm(1.95,0,top+.15);
 else if(i===4||i===7)arm(3.95,0,top);
 else if(i>10||i===8)arm(0,1.8,top+.2);
 else if(i!==5)arm(1.8,0,top+.15);
}
for(const x of [1242,1260,1284,1300]){
 girder([x,494,132.6],[x,489,132.6],'pipe shelf');
 girder([x,494,128.6],[x,490,132.6],'brace');
}
girder([1242,490,132.6],[1236,490,132.6],'pipe shelf');
girder([1236,490,132.6],[1236,506,132.6],'tie');
girder([1236,506,132.6],[1236,524,132.6],'tie');
girder([1236,524,132.6],[1240,524,132.6],'pipe shelf');
girder([1242,494,146.5],[1246,494,147.1],'tie');
girder([1246,494,147.1],[1300,494,147.1],'tie');
girder([1300,494,147.15],[1300,496,147.15],'tie');
girder([1300,496,147.15],[1300,512,131.15],'stringer');
girder([1300,512,131.15],[1300,515,131.15],'tie');
for(const h of [109,117,127,132.5])girder([1336,462,h],[1335,462,h],'riser bracket');
girder([1336,462,132.5],[1336,488,132.5],'tie');
girder([1334,488,132.5],[1336,488,132.5],'tie');
girder([1336,462,98],[1336,488,132.5],'brace');
const [u,y0,z0]=intake;
const z=133.75;
const pumps=[[1334,462,103],[1334,462,120]];
const lifts=[103-z0,120-103,z-120];
assert(lifts[0]<10&&lifts[1]<20&&lifts[2]<20);
const pipeRuns=[
 [[1360,y0,z0],[1334,y0,z0],[1334,462,z0],pumps[0]],
 pumps,
 [pumps[1],[1334,462,z],[1334,490,z],[1328,490,z]],
 [[1328,490,z],[1284,490,z]],
 [[1284,490,z],[1242,490,z]],
 [[1242,490,z],[1236,490,z],[1236,524,z],[1240,524,z]]
];
const rot=K.quatFromAxes([0,0,1],[0,1,0]);
const boost=pumps.map(p=>add(lib.get('Build_PipelinePump_C',['10013']),p,rot));
const pipe=lib.get('Build_Pipeline_C',['10013'],o=>o.properties.mSplineData.values.length===2);
let before;
for(const [i,run] of pipeRuns.entries()){
 const h=add(pipe,run[0]);
 const sp=pipeSpline(run.map(p=>K.mul(K.sub(p,run[0]),100)),1.75);
 setPipeSpline(h,sp);
 const len=run.slice(1).reduce((sum,p,i)=>sum+K.len(K.sub(p,run[i])),0);
 assert(len<55);
 if(before)K.connect(...before,h,'PipelineConnection0');
 before=[h,'PipelineConnection1'];
 if(i<2){
  K.connect(...before,boost[i],'Connection0');
  before=[boost[i],'Connection1'];
 }
}
const V=([x,y,z])=>({x,y,z});
const pole=add(lib.get('Build_PowerPoleMk1_C',['10013']),[1338,474,104]);
const electric=[[1338,474,111],...pumps.map(p=>K.add(p,K.qrot(rot,[1.78,.45,1.12])))];
for(const [i,h] of boost.entries()){
 const A=pole.c[K.powerComp(pole)],B=h.c[K.powerComp(h)],from=local(electric[0]),to=local(electric[i+1]);
 const {e}=add(lib.get('Build_PowerLine_C',['10013']),electric[i+1]);
 e.specialProperties.source=K.objRef(A.instanceName);e.specialProperties.target=K.objRef(B.instanceName);
 const w=e.properties.mWireInstances.values[0].properties;
 w.Locations[0].value=V(from);w.Locations[1].value=V(to);
 w.CachedRelativeLocations[0].value=V(K.sub(from,to));w.CachedRelativeLocations[1].value=V([0,0,0]);
 e.properties.mCachedLength.value=K.len(K.sub(to,from));
 K.addWire(A,e.instanceName);K.addWire(B,e.instanceName);
}
const bp=K.makeBlueprint(base,name,objects,[17,11,8],'P1 raw water / dual lift / close both field joints after pole connection');
const prices={...loadGameData().gameData.buildings};
if(!prices.Build_CatwalkCorner_C?.buildCost?.length)prices.Build_CatwalkCorner_C=prices.Build_CatwalkStraight_C;
bp.header.itemCosts=stampCost(objects,prices,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const w=K.writeBlueprint(bp,folder,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
assert.equal(copy.objects.length,objects.length);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const entities=copy.objects.filter(o=>o.transform).length;
console.log(name,origin,entities,cost);
fs.writeFileSync(folder+'main.json',JSON.stringify({name,origin,anchor:[1298,488,88],entities,intake,end,pipeRuns,electric,pumps,lifts,deck,path,pads,members,guards,cost},null,1)+'\n');
