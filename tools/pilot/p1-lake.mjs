// P1 north landing, intake stairs and lower service deck. All surveyed coordinates in game metres.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/l2-live/',import.meta.url));
const {poles,deck,stairs,pads:bearings}=JSON.parse(fs.readFileSync(folder+'lake-survey.json'));
const src=folder+'../hm1-live/HUB-Mk2-ASSEMBLED';
const base=K.loadBlueprint(src+'.sbp',src+'.sbpcfg');
const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327']);
const factory=new K.Factory(1967100000),name='HUB-P1-Lake';
const origin=[1316,494,88],objects=[],pads=[],members=[],guards=[],path=[];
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

for(const x of [1306,1310,1314,1318])guard(x,500,132,90);
for(const y of [502,506,510,514])guard(1304,y,132,0);
for(const y of [502,506])guard(1320,y,132,0);
for(const y of [510,514])guard(1328,y,132,0);
// Full rails are 4 m. Use a pair of 2 m end returns at each narrow transition.
for(const [y,z] of [[508,132],[480,104]])for(const x of [1320,1326]){
 girder([x,y,z+.95],[x+2,y,z+.95],'return');
 girder([x+1,y,z],[x+1,y,z+.95],'guard');
}

for(const x of [1314,1318,1322,1326])guard(x,472,104,90);
for(const x of [1314,1318])guard(x,480,104,90);
for(const x of [1312,1328])for(const y of [474,478])guard(x,y,104,0);
for(const p of stairs){
 path.push({kind:'Stairs',p,yaw:90});add(lib.get('Build_CatwalkStairs_C',['11103']),p,90);
}
for(const [i,b] of bearings.entries()){
 const {x,y,ground}=b,z=Math.floor(ground);
 assert(b.valid&&ground>=90&&ground<99);
 pads.push({center:[x,y,z],ground});
 add(foot,[x,y,z]);
 const top=[130.5,130.5,130.5,117.2,102.5,102.5][i];
 girder([x,y,z+2],[x,y,top],'column');
 const r=i===3?1.95:3.9;
 girder([x-r,y,top],[x+r,y,top],'cap');
}
girder([1308,512,130.5],[1324,512,130.5],'tie');
girder([1316,501,130.5],[1316,515,130.5],'tie');
girder([1316,476,102.5],[1324,476,102.5],'tie');
girder([1324,479,102.2],[1324,508,131.2],'stringer');
girder([1324,476,102.5],[1324,479,102.2],'tie');
girder([1324,512,130.5],[1324,507.3,130.5],'tie');
girder([1324,494,94],[1324,512,129],'brace');
girder([1324,512,96],[1308,512,129],'brace');
girder([1308,512,97],[1324,512,129],'brace');
const V=([x,y,z])=>({x,y,z});
const posts=poles.slice(1).map(([x,y,z])=>add(lib.get('Build_PowerPoleMk1_C',['10013']),[x,y,z-7]));
for(let i=1;i<posts.length;i++){
 const a=posts[i-1],b=posts[i],A=a.c[K.powerComp(a)],B=b.c[K.powerComp(b)];
 const from=local(poles[i]),to=local(poles[i+1]);
 assert(K.len(K.sub(from,to))<9000);
 const {e}=add(lib.get('Build_PowerLine_C',['10013']),poles[i+1]);
 e.specialProperties.source=K.objRef(A.instanceName);e.specialProperties.target=K.objRef(B.instanceName);
 const w=e.properties.mWireInstances.values[0].properties;
 w.Locations[0].value=V(from);w.Locations[1].value=V(to);
 w.CachedRelativeLocations[0].value=V(K.sub(from,to));w.CachedRelativeLocations[1].value=V([0,0,0]);
 e.properties.mCachedLength.value=K.len(K.sub(to,from));
 K.addWire(A,e.instanceName);K.addWire(B,e.instanceName);
}
const bp=K.makeBlueprint(base,name,objects,[3,6,7],'P1 water access / north gate at X 1308 / 7 flights to Z 104');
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
fs.writeFileSync(folder+'lake.json',JSON.stringify({name,origin,entities,poles,deck,path,pads,members,guards,cost},null,1)+'\n');
