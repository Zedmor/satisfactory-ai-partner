// Field blocks, world metres. All materials are native and all links inside a stamp are reciprocal.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
const out=path.resolve(process.argv[2]),gd=loadGameData().gameData;
const lib=new K.TemplateLib(path.join(ROOT,'downloads'),['10013','10327','2475','2654','4047','10412','11103','8369','8371']);
const f=new K.Factory(1947000000),recipes=JSON.parse(fs.readFileSync(new URL('../planner/recipe-paths.json',import.meta.url)));
const prefix=path.join(out,'../hm1-live/HUB-Mk2-ASSEMBLED');
const base=K.loadBlueprint(prefix+'.sbp',prefix+'.sbpcfg');
const v=([x,y,z])=>({x,y,z});
const cm=v=>K.mul(v,100);
const stock=cls=>{
 const entity=base.objects.find(o=>K.short(o.typePath)===cls);
 assert(entity,cls);
 return {cls,entity,comps:base.objects.filter(c=>c.parentEntityName===entity.instanceName)};
};
const slab=stock('Build_Foundation_Concrete_8x1_C');
const foot=lib.get('Build_Foundation_Concrete_8x4_C',['10412']);
const tube=lib.get('Build_Pipeline_C',['10013'],o=>o.properties.mSplineData.values.length===2);
const belt=lib.get('Build_ConveyorBeltMk1_C',['10013','8371','11103'],o=>o.properties.mSplineData.values.length===2);
const pole=lib.get('Build_PowerPoleMk1_C',['10013']);
let objects=[],origin;
function add(t,p,yaw=0,recipe){
 const h=f.clone(t,cm(K.sub(p,origin)),K.quatYaw(yaw));K.emptyInventories(h);
 for(const k of ['mPendingPotential','mCurrentPotential','mCurrentFuelClass','mCurrentFuelAmount','mCurrentManufacturingProgress','mTimeSinceStartStopProducing','mBuildTimeStamp'])delete h.e.properties[k];
 if(recipe){
  assert(recipes[recipe]);h.e.properties.mCurrentRecipe=K.objProp('mCurrentRecipe',recipes[recipe]);
  for(const c of Object.values(h.c)){
   const filters=c.properties.mAllowedItemDescriptors;
   if(filters)filters.values=filters.values.map(()=>K.objRef(''));
  }
 }
 h.p=p;objects.push(...h.all);return h;
}
function wire(a,b){
 const A=a.c[K.powerComp(a)],B=b.c[K.powerComp(b)],from=K.tr(a.e),to=K.tr(b.e);
 assert(K.len(K.sub(from,to))<9600);
 const h=add(lib.get('Build_PowerLine_C',['10013']),b.p);
 h.e.specialProperties.source=K.objRef(A.instanceName);h.e.specialProperties.target=K.objRef(B.instanceName);
 const w=h.e.properties.mWireInstances.values[0].properties;
 w.Locations[0].value=v(from);w.Locations[1].value=v(to);
 w.CachedRelativeLocations[0].value=v(K.sub(from,to));w.CachedRelativeLocations[1].value=v([0,0,0]);
 h.e.properties.mCachedLength.value=K.len(K.sub(to,from));
 K.addWire(A,h.e.instanceName);K.addWire(B,h.e.instanceName);
}
function run(t,start,end,pts,first,last){
 const fluid=t===tube;
 const names=fluid?['PipelineConnection0','PipelineConnection1']:['ConveyorAny0','ConveyorAny1'];
 let prev=start;
 const tangents=pts.map((p,i)=>K.unit(i===0?first??K.sub(pts[1],p):i===pts.length-1?last??K.sub(p,pts[i-1]):K.add(K.unit(K.sub(p,pts[i-1])),K.unit(K.sub(pts[i+1],p)))));
 for(let i=1;i<pts.length;i++){
  const h=add(t,pts[i-1]),d=cm(K.sub(pts[i],pts[i-1])),n=K.len(d);
  assert(n>120&&n<4900);
  const [a,b]=h.e.properties.mSplineData.values.map(o=>o.properties);
  a.Location.value=v([0,0,0]);b.Location.value=v(d);
  a.ArriveTangent.value=v(tangents[i-1]);a.LeaveTangent.value=v(K.mul(tangents[i-1],n*(fluid?1:.5)));
  b.ArriveTangent.value=v(K.mul(tangents[i],n*(fluid?1:.5)));b.LeaveTangent.value=v(tangents[i]);
  if(prev)K.connect(...prev,h,names[0]);prev=[h,names[1]];
 }
 if(end)K.connect(...prev,...end);
}
function grid(x,y,z,n,m){
 for(let i=0;i<n;i++)for(let j=0;j<m;j++)add(slab,[x+4+8*i,y+4+8*j,z-.5]);
}
function support(x,y,z,bottom){
 for(let t=z-1;t>bottom-1;t-=4)add(foot,[x,y,t-2]);
}
function issue(name,dims,desc){
 const bp=K.makeBlueprint(base,name,objects,dims,desc);
 bp.header.itemCosts=stampCost(objects,gd.buildings,lib);
 K.fixStructSizes(objects,bp.header.saveVersion);
 const w=K.writeBlueprint(bp,out,name);
 const copy=K.loadBlueprint(w.sbp,w.cfg,name);
 const check=K.checkReferences(copy.objects);
 assert.deepEqual(check.errors,[]);assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);assert.equal(objects.length,copy.objects.length);
 console.log(name,JSON.stringify(Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]))),check.stats);
 objects=[];
}
function power(){
 origin=[594,-652,100];
 grid(560,-636,116,8,6);
 for(const [x,y,b]of [[564,-632,111],[620,-632,107],[564,-608,109],[620,-608,111],[564,-592,111],[620,-592,111],[588,-616,108],[596,-592,111]])support(x,y,116,b);
 const ref=add(lib.get('Build_OilRefinery_C',['10013']),[576,-624,116],180,'Recipe_LiquidFuel_C');
 const sink=add(lib.get('Build_ResourceSink_C',['8371']),[574,-598,116],180);
 run(belt,[ref,'Output1'],[sink,'Input0'],[[574,-615,117],[574,-603,117]]);
 const gen=lib.get('Build_GeneratorFuel_C',['8369']);
 const a=add(gen,[592,-599,116]),b=add(gen,[612,-599,116]);
 const cross=add(lib.get('Build_PipelineJunction_Cross_C',['10013']),[592,-612,117.75]);
 const z=117.75;
 run(tube,[ref,'PipeOutputFactory'],[cross,'Connection0'],[[578,-615,z],[581,-612,z],[591,-612,z]],[0,1,0],[1,0,0]);
 run(tube,[cross,'Connection2'],[a,'FGPipeConnectionFactory'],[[592,-611,z],[592,-607.6,z]]);
 run(tube,[cross,'Connection1'],[b,'FGPipeConnectionFactory'],[[593,-612,z],[608,-612,z],[612,-607.6,z]],[1,0,0],[0,1,0]);
 const oil=[[627.14688750997,-712.71131857633,125.15477539062],[621,-710.77,125.2],[605,-701,125.2],[578,-681,125.2],[578,-650,120],[578,-633,z]];
 const yaw=162.46671449637*Math.PI/180;
 run(tube,null,[ref,'PipeInputFactory'],oil,[Math.cos(yaw),Math.sin(yaw),0],[0,1,0]);
 const p=add(pole,[585,-629,116]),q=add(pole,[603,-616,116]);
 for(const pair of [[p,q],[p,ref],[p,sink],[q,a],[q,b]])wire(...pair);
 issue('HUB-Power-South',[10,17,7],'South utility block. 60 crude to 40 fuel and 30 polymer resin per min. Only the new resin discharge feeds the sink.');
}
power();
function access(){
 origin=[700,-830,90];
 const cat=(kind,x,y,z,angle)=>add(lib.get('Build_Catwalk'+kind+'_C',['11103']),[x,y,z],angle);
 cat('Straight',762,-940,96,90);
 for(let i=0;i<13;i++)cat('Stairs',762,-936+4*i,96+4*i,90);
 for(let y=-884;y<-720;y+=4)cat('Straight',762,y,148,90);
 cat('T',762,-720,148,0);
 for(let x=758;x>=646;x-=4)cat('Straight',x,-720,148,180);
 add(slab,[640,-720,147.5]);
 const beam=stock('Build_Beam_C');
 function member(a,b){
  const d=K.sub(b,a),n=Math.ceil(K.len(d)/31.99);
  for(let i=0;i<n;i++){
   const ex=K.unit(d),ey=K.unit(K.cross(Math.abs(ex[2])>.99?[1,0,0]:[0,0,1],ex));
   const h=add(beam,K.add(a,K.mul(d,i/n)));
   h.e.transform.rotation=K.quatFromAxes(ex,ey);h.e.properties.mLength.value=K.len(d)*100/n;
  }
 }
 for(const [x,y,b,z] of [[762,-924,92,107],[764,-870,97,147.35],[762,-796,97,147.35],[762,-776,104,147.35],[762,-720,118,147.35],[716,-720,126,147.35],[668,-720,108,147.35],[643,-720,105,146.35]]){
  add(lib.get('Build_PillarBase_C',['11103']),[x,y,b]);
  member([x-1.1,y,b],[x-1.1,y,z]);member([x+1.1,y,b],[x+1.1,y,z]);
  member([x-1.1,y,b],[x+1.1,y,z]);member([x-4,y,z],[x+2,y,z]);
 }
 issue('HUB-Access-B',[17,29,9],'Hamburg service footbridge. Clear north stairs to high-level oil inspection deck.');
}
access();
// Secondary access on the station side of the live conveyor. Dimensions in metres.
function stationSteps(){
 origin=[770,-855,93.2];
 for(let i=0;i<14;i++)add(lib.get('Build_CatwalkStairs_C',['11103']),[774,-885+4*i,93.2+4*i],90);
 for(const x of [774,766])add(slab,[x,-827,148.7]);
 const beam=stock('Build_Beam_C');
 for(const [x,y,z] of [[774,-874,104],[774,-854,124],[774,-834,144],[774,-827,148.2],[766,-827,148.2]]){
  for(let t=93;t<z;t+=30){
   const h=add(beam,[x,y,t]);
   h.e.transform.rotation=K.quatFromAxes([0,0,1],[0,1,0]);h.e.properties.mLength.value=Math.min(z-t,30)*100;
  }
 }
 issue('HUB-StationSteps',[2,9,8],'Station side stairs to the district service bridge, clear of the receiving belt.');
}
stationSteps();
