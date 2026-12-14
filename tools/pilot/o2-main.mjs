// O2-A shore route. The two straight closing spools are native field placements.
import * as K from '../planner/bp-kit.mjs';
import {ROOT,loadGameData} from '../planner/savelib.mjs';
import {stampCost,pieceCost} from '../planner/blueprint-cost.mjs';
import {pipeSpline,setPipeSpline} from '../planner/pipe-spline.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/o2/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(root+'commission/'+k+'.json'));
const folder='production/F-O2/issue/',name='HUB-O2-Crude';
const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327']);
const base=K.loadBlueprint(root+folder+'HUB-O2-Frame.sbp',root+folder+'HUB-O2-Frame.sbpcfg');
const factory=new K.Factory(1907400000);
const site=read('main-siting'),a=read('oil-ports').pipes.rows[0],b=read('process-ports').find(t=>t.loc.y===-21200);
const coord=p=>['x','y','z'].map(k=>p[k]/100);
const start=coord(a.ports.FGPipeConnectionFactory),end=coord(b.ports.ConnectionAny1);
const [x,y,z]=start,H=139.75;
assert(!a.ports.FGPipeConnectionFactory.linked&&!b.ports.ConnectionAny1.linked);
assert(Math.abs(x-494.04)<.01&&Math.abs(y+39.84)<.01&&H-z<7);
assert(K.len(K.sub(end,[538,-212,137.75]))<.001);
assert(site.air.length>450&&site.air.every((r,i)=>!r.hit||(i<4&&r.actor===a.name)||(i>site.air.length-7&&r.actor===b.name)));
const origin=[516,-122,124],objects=[],members=[],pads=[];
function stock(cls){
 const entity=base.objects.find(o=>K.short(o.typePath)===cls);
 return {cls,entity,comps:base.objects.filter(o=>o.parentEntityName===entity.instanceName)};
}
const beam=stock('Build_Beam_C'),foot=stock('Build_Foundation_Concrete_8x4_C'),plinth=stock('Build_Foundation_Concrete_8x1_C');
function add(t,p,rot=K.quatYaw(0)){
 const h=factory.clone(t,K.mul(K.sub(p,origin),100),rot);
 delete h.e.properties.mBuildTimeStamp;
 objects.push(...h.all);
 return h;
}
function girder(p,q,role){
 const d=K.sub(q,p),u=K.unit(d),v=K.unit(K.cross(Math.abs(u[2])>.99?[0,1,0]:[0,0,1],u));
 assert(K.len(d)>=.5&&K.len(d)<32);
 const {e}=add(beam,p,K.quatFromAxes(u,v));
 e.properties.mLength.value=100*K.len(d);
 members.push({p,q,role});
}
assert.equal(site.terrain.length,65);
assert.equal(site.padTest.length,117);
assert(site.padTest.every(t=>!t.hit||t.kind==='LandscapeStreamingProxy'));
for(const [i,[px,py]] of site.pads.entries()){
 const samples=site.terrain.slice(5*i,5*i+5);
 const ground=samples[0].z;
 assert(samples.every(v=>v.kind==='LandscapeStreamingProxy'&&v.z>=128&&v.z<135));
 assert(samples[0].x===px&&samples[0].y===py);
 const depth=i<2?1:4,pz=i<2?131.6:Math.floor(ground),center=[px,py,pz];
 assert(samples.every(s=>Math.abs(s.z-pz)<depth/2));
 add(i<2?plinth:foot,center);
 pads.push({center,ground,depth});
 const deck=i<2?z:i===2?H-(H-z)*4/24:i===12?137.75:H;
 const level=deck-1.2;
 const cx=px,cy=py;
 const span=i>=6&&i<=9?[0,1.75,0]:[1.75,0,0],cap=[cx,cy,level];
 if(i>=2)girder([cx,cy,pz+depth/2],cap,'leg');
 girder(K.sub(cap,span),K.add(cap,span),'saddle');
}
// Carry the east leg over the rocky bank on a shelf tied into the deck edge.
girder([544,-164,135.5],[547,-164,135.5],'outrigger');
girder([547,-164,135.5],[547,-164,138.55],'post');
girder([547,-164,138.55],[551.5,-164,138.55],'shelf');
girder([547,-164,135.5],[550,-164,138.55],'brace');
const runs=[
 [[x,-36,z],[x,-32,z],[484,-32,z],[484,-56,z]],
 [[484,-56,z],[484,-80,H],[484,-103,H]],
 [[484,-103,H],[484,-141,H],[494,-141,H]],
 [[494,-141,H],[542,-141,H]],
 [[542,-141,H],[550,-141,H],[550,-187,H]],
 [[550,-187,H],[550,-198,H],[550,-208,137.75],[550,-212,137.75],[546,-212,137.75]]
];
// Keep the gradient transition inside its own piece, with tangent continuity across the joint.
runs[0][3]=runs[1][0]=[484,-52,z];runs[1].splice(1,0,[484,-56,z]);
const template=lib.get('Build_Pipeline_C',['10013'],o=>o.properties.mSplineData.values.length===2);
let prev;
const samples=[],lengths=[];
for(const [i,path] of runs.entries()){
 if(i)assert.deepEqual(path[0],runs[i-1].at(-1));
 const h=add(template,path[0]);
 const sp=pipeSpline(path.map(p=>K.mul(K.sub(p,path[0]),100)),1.7);
 setPipeSpline(h,sp);
 const {length}=pieceCost(h.e,'Build_Pipeline_C');
 assert(length<55);
 lengths.push(length);
 for(let j=1;j<sp.points.length;j++){
  const u=sp.points[j-1],v=sp.points[j],n=Math.ceil(K.len(K.sub(u.loc,v.loc))/35);
  for(let k=0;k<=n;k++){
   const t=k/n;
   samples.push(u.loc.map((x,d)=>path[0][d]+((1-3*t*t+2*t*t*t)*x+(t-2*t*t+t*t*t)*u.leave[d]+
    (3*t*t-2*t*t*t)*v.loc[d]+(t*t*t-t*t)*v.arrive[d])/100));
  }
 }
 if(prev)K.connect(prev,'PipelineConnection1',h,'PipelineConnection0');
 prev=h;
}
assert(Math.max(...samples.map(p=>p[2]))-z<7);
const bp=K.makeBlueprint(base,name,objects,[10,24,3],'O2-A / crude supply / close at pump and inlet tank with Mk.1 pipe');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
K.writeBlueprint(bp,root+folder,name);
const copy=K.loadBlueprint(root+folder+name+'.sbp',root+folder+name+'.sbpcfg');
const check=K.checkReferences(copy.objects);
assert.deepEqual(check.errors,[]);
assert.equal(check.stats.conveyorLinks,10);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const data={name,bp:folder+name,origin,yaw:0,pads,members,runs,lengths,start,end,cost,entities:copy.objects.filter(o=>o.transform).length};
fs.writeFileSync(root+'commission/main.json',JSON.stringify(data,null,1)+'\n');
fs.writeFileSync(root+'commission/main-trace.json',JSON.stringify(samples)+'\n');
console.log(data.entities,cost,lengths.map(v=>v.toFixed(3)),samples.length);
