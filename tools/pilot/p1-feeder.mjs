// P1 terminal bypass and south access. All surveyed coordinates in game metres.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/l2-live/',import.meta.url));
const {poles,deck,bearings}=JSON.parse(fs.readFileSync(folder+'feeder-survey.json'));
const src=folder+'../hm1-live/HUB-Mk2-ASSEMBLED';
const base=K.loadBlueprint(src+'.sbp',src+'.sbpcfg');
const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327']);
const factory=new K.Factory(1965100000),name='HUB-P1-Feeder';
const origin=[1280,578,90],objects=[],pads=[],members=[],guards=[],path=[];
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
// 4 m openings at the upper stair, 8 m at the train and hall.
for(let x=1290.25;x<1328;x+=4)guard(x,558,183.2,90);
for(let x=1290.25;x<1320;x+=4)guard(x,566,183.2,90);
for(let y=560;y<606;y+=4)guard(1328.25,y,183.2,0);
for(let y=568;y<606;y+=4)if(y!==580&&y!==584)guard(1320.25,y,183.2,0);
for(const x of [1322.25,1326.25])guard(x,606,183.2,90);
guard(1288.25,564,183.2,0);
for(const x of [1250,1254])guard(x,564,132,90);
for(const y of [558,562])for(const x of [1248,1256])guard(x,y,132,0);
function step(kind,p,yaw){
 path.push({kind,p,yaw});add(lib.get('Build_Catwalk'+kind+'_C',['11103']),p,yaw);
}
for(let i=0;i<13;i++)step('Stairs',[1238.25+4*i,560,131.2+4*i],0);
step('Corner',[1234.25,560,131.2],180);
step('Straight',[1234.25,556,131.4],90);
step('Corner',[1234.25,552,131.6],-90);
for(let j=0;j<3;j++)step('Straight',[1238.25+4*j,552,131.8+.1*j],0);
const tops=[181.5,181.5,181.5,130.58,130.98,140.35,168.35,130.35,158.35,181.5];
for(const [i,b] of bearings.entries()){
 const {x,y,ground}=b,z=Math.floor(ground);
 assert(b.valid&&ground>92&&ground<110);
 const small=i===5;
 pads.push({center:[x,y,z],ground,small});
 add(small?lib.get('Build_PillarBase_C',['11103']):foot,[x,y,z]);
 const top=tops[i];
 girder([x,y,small?z+.5:z+2],[x,y,top],'column');
 const axis=i===1||i===2||i===5||i===6||i===8?1:0;
 const side=i===3||i===4||i===5||i===6||i===8?1.95:3.9;
 const a=[x,y,top+.2],b1=a.slice();a[axis]-=side;b1[axis]+=side;
 girder(a,b1,'cap');
}
girder([1292.25,562,181.7],[1324.25,562,181.7],'stringer');
girder([1324.25,562,181.7],[1324.25,602,181.7],'stringer');
girder([1234.25,560,130.4],[1234.25,552,130.8],'stringer');
girder([1234.25,552,130.8],[1249,552,131.15],'stringer');
girder([1236.25,560,130.3],[1288.25,560,182.3],'stringer');
for(const z of [117,145,172]){
 girder([1324.25,562,z],[1324.25,602,z],'tie');
 girder([1292.25,562,z],[1324.25,562,z],'tie');
}
for(const [x,y,z]of [[1324.25,562,145],[1324.25,582,117]]){
 girder([x,y,z],[x,y+20,z+27],'brace');
 girder([x,y+20,z],[x,y,z+27],'brace');
}
const V=([x,y,z])=>({x,y,z});
const posts=poles.slice(1,-1).map(([x,y,z])=>add(lib.get('Build_PowerPoleMk1_C',['10013']),[x,y,z-7]));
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
const bp=K.makeBlueprint(base,name,objects,[14,8,13],'P1 station / 13 flights to the west hall opening. Connect both ends manually.');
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
fs.writeFileSync(folder+'feeder.json',JSON.stringify({name,origin,anchor:[1279,577,90],entities,poles,deck,path,pads,members,guards,cost},null,1)+'\n');
