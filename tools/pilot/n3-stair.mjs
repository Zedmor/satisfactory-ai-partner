// The last turn from the N3 east gate to the existing P1 viaduct.
// Run in the planner workspace. No game writes. Coordinates are in metres.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,parseSave,cls,leaf,placedInstance} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import fs from 'node:fs';

const root=fileURLToPath(new URL('../planner/runs/n3/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(root+'commission/'+k+'.json'));
const name='HUB-N3-East-Stair',origin=[960,874,132],dims=[3,3,3];
const bpPath='production/F-N3/issue/'+name;
const file=process.argv[2],installed=process.argv.includes('--installed');
const digest=()=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const hash=digest(),world=parseSave(file);
assert.equal(world.header.sessionName,'test');
const lite=world.objs.find(o=>cls(o)==='FGLightweightBuildableSubsystem').specialProperties.buildables;
const rows=lite.flatMap(t=>t.instances.filter(placedInstance).map(o=>({
 kind:leaf(t.typeReference.pathName),p:K.mul(K.tr(o),.01),proxy:leaf(o.blueprintProxy?.pathName),r:o.transform.rotation,
 length:o.instanceSpecificData?.properties?.BeamLength?.value
})));
const same=(p,q)=>K.len(K.sub(p,q))<.005;
const rotation=(a,b)=>Math.abs(a.x*b.x+a.y*b.y+a.z*b.z+a.w*b.w)>.99999;
const anchor=(kind,p)=>{
 const hits=rows.filter(t=>t.kind===kind&&same(t.p,p));
 assert.equal(hits.length,1,kind+' at '+p);
 return hits[0];
};
const start=[948,868,136],finish=[966,882,148];
const gate=anchor('Build_Wall_Concrete_Gate_8x4_C',start);
assert.equal(gate.proxy,read('placed-HUB-P1-N3-Works').proxy);
const deck=anchor('Build_Foundation_Concrete_8x1_C',[964,880,147.5]);
for(const [kind,p] of [['Build_SteelWall_8x1_C',[964,876,148]],['Build_SteelWall_8x1_C',[964,884,148]],['Build_PillarMiddle_C',[964,880,136.5]]]){
 assert.equal(anchor(kind,p).proxy,deck.proxy);
}
const proxies=world.objs.filter(o=>cls(o)==='FGBlueprintProxy'&&o.properties.mBlueprintName?.value?.value===name);
assert.equal(proxies.length,installed?1:0,'Unexpected placement count');
const {base,lib,objects,add,steel,members}=conveyorKit(root,origin,origin,0,1987650000);
const path=[];
let tip=start;
function tile(kind,x,y,z,yaw){
 const p=[x,y,z],className='Build_Catwalk'+kind+'_C';
 const end=(deg,rise=0)=>K.add(p,[2*Math.round(Math.cos(deg*Math.PI/180)),2*Math.round(Math.sin(deg*Math.PI/180)),rise]);
 const a=end(yaw+180),b=kind==='Corner'?end(yaw+90):end(yaw,kind==='Stairs'?4:kind==='Ramp'?2:0);
 assert(same(tip,a)||same(tip,b),'Disconnected landing '+p);
 const entry=tip;
 tip=same(tip,a)?b:a;
 add(lib.get(className,kind==='Ramp'?['10412']:['11103']),p,K.quatYaw(yaw));
 path.push({kind,p,yaw,entry,exit:tip});
}
tile('Straight',950,868,136,0);
for(let i=0;i<3;i++)tile('Stairs',954+4*i,868,136+4*i,0);
tile('Corner',966,868,148,0);
tile('Ramp',966,872,148,90);
tile('Straight',966,876,150,90);
tile('Ramp',966,880,148,-90);
assert.deepEqual(tip,finish);
// Twin stringers are seated on the hall rim and a braced landing carried
// by the existing concrete pier. Leave 0.45 m below the crossover steel.
for(const d of [-1.45,1.45]){
 const rail=[[948,868+d,135.45],[952,868+d,135.45],[964,868+d,147.45],
  [966-d,868+d,147.45],[966-d,870,147.45],[966-d,874,149.45],
  [966-d,878,149.45],[966-d,880.8,148.05]];
 for(let i=1;i<rail.length;i++)steel(rail[i-1],rail[i],'stringer');
}
for(const x of [964.55,967.45]){
 steel([964+(x<966?-.95:.95),878.4,136],[x,868,146.95],'pier brace');
}
steel([963.65,868,146.95],[967.85,868,146.95],'landing crosshead');
steel([964.55,876,149.45],[964.55,876,149],'parapet seat');
steel([967.45,876,149.45],[967.45,876,149],'parapet seat');
const prices={...loadGameData().gameData.buildings};
for(const k of ['Build_CatwalkCorner_C','Build_CatwalkRamp_C']){
 if(!prices[k]?.buildCost?.length)prices[k]=prices.Build_CatwalkStraight_C;
}
const bp=K.makeBlueprint(base,name,objects,dims,'N3 east gate to P1 viaduct. Floor 136 m, crest 150 m, deck 148 m. Keep both railings.');
bp.header.itemCosts=stampCost(objects,prices,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const roots=objects.filter(o=>o.transform).map(o=>({kind:K.short(o.typePath),p:K.add(origin,K.mul(K.tr(o),.01)),r:o.transform.rotation,length:o.properties.mLength?.value}));
assert.equal(roots.length,path.length+members.length);
for(const p of [...roots.map(t=>t.p),...members.map(m=>m.q),start,finish]){
 const [x,y,z]=K.sub(p,origin);
 assert(Math.abs(x)<=12&&Math.abs(y)<=12&&z>=0&&z<=24);
}
if(!installed)K.writeBlueprint(bp,root+'production/F-N3/issue/',name);
const copy=K.loadBlueprint(root+bpPath+'.sbp',root+bpPath+'.sbpcfg');
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
assert.equal(copy.objects.length,objects.length);
const saved=copy.objects.filter(o=>o.transform);
for(const [i,o] of saved.entries()){
 const t=roots[i];
 assert.equal(K.short(o.typePath),t.kind);
 assert(same(K.add(origin,K.mul(K.tr(o),.01)),t.p)&&rotation(o.transform.rotation,t.r));
 if(t.kind==='Build_Beam_C')assert(Math.abs(o.properties.mLength.value-t.length)<.1);
}
const cost=Object.fromEntries(copy.header.itemCosts.map(([r,n])=>[K.short(r.pathName),n]));
const sha=createHash('sha256').update(fs.readFileSync(root+bpPath+'.sbp')).update(fs.readFileSync(root+bpPath+'.sbpcfg')).digest('hex');
if(installed){
 const receipt=read('stair-placed'),request=read('stair-sent');
 assert.equal(receipt.stamp,name);
 assert.equal(request.sha,sha);
 assert.deepEqual(receipt.pose,[958,874,132,0]);
 assert(same(K.mul(K.tr(proxies[0]),.01),receipt.pose.slice(0,3)));
 assert.deepEqual([request.x,request.y,request.z,request.yaw],[95800,87400,13200,0]);
 assert.equal(leaf(proxies[0].instanceName),receipt.proxy);
 assert(Number(world.header.saveDateTime)/1000>receipt.at);
 assert.deepEqual(receipt.charged,cost);
 for(const [item,n] of Object.entries(cost))assert.equal(request.before[item]-(receipt.after[item]||0),n);
 const asbuilt=rows.filter(t=>t.proxy===receipt.proxy);
 assert.equal(asbuilt.length,roots.length);
 for(const t of roots){
  const i=asbuilt.findIndex(v=>v.kind===t.kind&&same(v.p,t.p)&&rotation(v.r,t.r));
  assert(i>=0,'Check '+t.kind+' at '+t.p);
  if(t.kind==='Build_Beam_C')assert(Math.abs(asbuilt[i].length-t.length)<.1,'Beam length at '+t.p);
  asbuilt.splice(i,1);
 }
 const profile=read('stair-profile');
 assert.equal(profile.sha,sha);
 assert(profile.at>receipt.at);
 const route=[[944,868,136],start,[952,868,136],[964,868,148],[966,868,148],
  [966,870,148],[966,874,150],[966,878,150],finish,[966,883,148],[970,883,148],[970,880,148]];
 const samples=[route[0]];
 for(let i=1;i<route.length;i++){
  const from=route[i-1],d=K.sub(route[i],from),steps=Math.hypot(d[0],d[1])*2;
  for(let j=1;j<=steps;j++)samples.push(K.add(from,K.mul(d,j/steps)));
 }
 assert.equal(samples.length,89);
 for(const key of ['air','support']){
  assert.equal(profile[key].length,samples.length);
  for(const [i,[p,result]] of profile[key].entries()){
   const [x,y,z]=samples[i];
   const clearance=(x>=952&&x<964&&y===868)?1.5:1.15;
   assert(same(p,[x,y,key==='air'?z+clearance:z]));
   assert.equal(result.hit,key==='support');
  }
 }
}
assert.equal(hash,digest());
const report={name,origin,dims,bp:bpPath,hash,sha,installed,start,finish,path,members,roots,cost};
fs.writeFileSync(root+'commission/stair'+(installed?'-verified':'')+'.json',JSON.stringify(report,null,1)+'\n');
console.log(name,installed?'verified':'review',roots.length,cost);
