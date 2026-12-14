// G3 east slab to E1 west sliding door. Metres, Unreal axes.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {fileURLToPath} from 'node:url';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/hm1-live/',import.meta.url));
const base=K.loadBlueprint(root+'HUB-Mk2-ASSEMBLED.sbp',root+'HUB-Mk2-ASSEMBLED.sbpcfg');
const out=root+'../e1/production/F-E1/issue/';
const lib=new K.TemplateLib(ROOT+'/downloads',['11103','10412','10013','10327','2475','2654','4047']);
const entity=base.objects.find(o=>K.short(o.typePath)==='Build_Beam_C');
const beam={cls:'Build_Beam_C',entity,comps:base.objects.filter(c=>c.parentEntityName===entity.instanceName)};
const fac=new K.Factory(1918990000),objs=[],spans=[],path=[];
const name='HUB-E1-Stair',origin=[656,-658,96];
const where=p=>K.mul(K.sub(p,origin),100);
function add(t,p,yaw){
 const h=fac.clone(t,where(p),K.quatYaw(yaw));
 delete h.e.properties.mBuildTimeStamp;
 objs.push(...h.all);return h.e;
}
function cat(kind,x,y,z,angle){
 const p=[x,y,z];
 add(lib.get('Build_Catwalk'+kind+'_C',kind==='Ramp'?['10412']:['11103']),p,angle);
 path.push({kind,p,angle});
}
// 4 m landing, 24 m rise, 4 m landing. Keep the main span west of the G3 feeder socket.
for(let i=0;i<8;i++)cat(i===0||i===7?'Straight':'Stairs',626+4*i,-616,116+4*Math.min(6,Math.max(0,i-1)),0);
cat('Corner',658,-616,140,90);
for(let y=-620;y>-700;y-=4)cat('Straight',658,y,140,-90);
cat('Corner',658,-700,140,-90);
for(let x=662;x<=686;x+=4)cat('Straight',x,-700,140,0);
const dir=yaw=>[Math.round(Math.cos(yaw*Math.PI/180)),Math.round(Math.sin(yaw*Math.PI/180)),0];
function ends({kind,p,angle}){
 const end=(yaw,z=0)=>K.add(K.add(p,K.mul(dir(yaw),2)),[0,0,z]);
 return [end(angle+180),kind==='Corner'?end(angle+90):end(angle,kind==='Stairs'?4:kind==='Ramp'?2:0)];
}
let tip=[624,-616,116];
for(const tile of path){
 const [a,b]=ends(tile);
 assert(a.every((v,i)=>v===tip[i])||b.every((v,i)=>v===tip[i]),JSON.stringify({tile,a,b,tip}));
 tip=K.len(K.sub(a,tip))===0?b:a;
}
assert.deepEqual(tip,[688,-700,140]);
function member(a,b){
 const d=K.sub(b,a),length=K.len(d);
 assert(length<32 && length>0);
 const o=add(beam,a,0);
 o.transform.rotation=K.quatFromAxes(K.unit(d),Math.abs(d[2])>.1?[0,1,0]:[0,0,1]);
 o.properties.mLength.value=length*100;
 spans.push([a,b]);
}
const pads=[];
const surveys=['bearings','second','third'].flatMap(n=>JSON.parse(fs.readFileSync(root+'../e1/survey/'+n+'.json')));
for(const [x,y,top,count] of [[632,-616,118.9,1],[648,-616,134.9,1],[658,-628,138.9,2],[658,-646,138.9,4],[663,-672,138.9,1],[664,-692,138.9,1],[680,-700,138.9,1]]){
 const hits=[-3,0,3].flatMap(dx=>[-3,0,3].map(dy=>surveys.find(o=>o.x===x+dx&&o.y===y+dy)));
 assert(hits.every(v=>v?.resolved));
 const ground=hits.map(v=>v.z/100);
 const z=Math.floor(Math.min(...ground))+1;
 assert(z-2<Math.min(...ground)&&z+2+4*(count-1)>Math.max(...ground));
 for(let j=0;j<count;j++){
  const center=[x,y,z+4*j];
  add(lib.get('Build_Foundation_Concrete_8x4_C',['10412']),center,0);
  pads.push({center,ground:ground[4]});
 }
 member([x,y,z+4*count-2.2],[x,y,top]);
 if(y===-616||y===-700)member([x,y-1.95,top],[x,y+1.95,top]);
 else{
  member([656.05,y,top],[Math.max(x,659.95),y,top]);
  if(x>660)member([x,y,top-6],[656.5,y,top]);
 }
}
for(const offset of [-1.45,1.45]){
 const rail=[[624,-616+offset,115.3],[628,-616+offset,115.3],[632,-616+offset,119.3],[648,-616+offset,135.3],[652,-616+offset,139.3],...[616-offset,628,646,672,692,700-offset].map(y=>[658+offset,-y,139.3]),[680,-700+offset,139.3],[688,-700+offset,139.3]];
 for(let j=1;j<rail.length;j++)member(rail[j-1],rail[j]);
}
// Check clearance to the actual straight G3–E1 line, including the crossing beneath the northbound span.
let clearance=Infinity;
for(const [a,b]of spans){
 for(let j=0;j<=100;j++){
  const p=K.add(a,K.mul(K.sub(b,a),j/100));
  const A=[620,-613.6,123],d=K.sub([689.5,-665,147],A);
  const t=Math.min(1,Math.max(0,K.sub(p,A).reduce((s,v,i)=>s+v*d[i],0)/K.len(d)**2));
  clearance=Math.min(clearance,K.len(K.sub(p,K.add(A,K.mul(d,t)))));
 }
}
assert(clearance>1.5,String(clearance));
const bp=K.makeBlueprint(base,name,objs,[8,11,6],'G3 to E1 / North bridge / 116 to 140 m');
const prices={...loadGameData().gameData.buildings};
if(!prices.Build_CatwalkCorner_C?.buildCost?.length)prices.Build_CatwalkCorner_C=prices.Build_CatwalkStraight_C;
bp.header.itemCosts=stampCost(objs,prices,lib);
K.fixStructSizes(objs,bp.header.saveVersion);
const w=K.writeBlueprint(bp,out,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
assert.equal(copy.objects.length,objs.length);
const cost=Object.fromEntries(copy.header.itemCosts.map(([ref,n])=>[K.short(ref.pathName),n]));
fs.writeFileSync(root+'../e1/commission/stair.json',JSON.stringify({name,origin,path,spans,pads,clearance,cost,bp:"production/F-E1/issue/"+name},null,2)+'\n');
console.log(name,cost,path.length,spans.length);
