// G3 east slab to R1 west sliding door. Metres, Unreal axes.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {fileURLToPath} from 'node:url';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/hm1-live/',import.meta.url));
const base=K.loadBlueprint(root+'HUB-Mk2-ASSEMBLED.sbp',root+'HUB-Mk2-ASSEMBLED.sbpcfg');
const out=root+'../r1/production/F-R1/issue/';
const lib=new K.TemplateLib(ROOT+'/downloads',['11103','10412','10013','10327','2475','2654','4047']);
const entity=base.objects.find(o=>K.short(o.typePath)==='Build_Beam_C');
const beam={cls:'Build_Beam_C',entity,comps:base.objects.filter(c=>c.parentEntityName===entity.instanceName)};
const fac=new K.Factory(1917990000),objs=[],spans=[],path=[];
const name='HUB-R1-Stair',origin=[656,-604,112];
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
for(let i=0;i<16;i++){
 const step=i-3;
 cat(step>=0&&step<6?'Stairs':'Straight',626+4*i,-604,116+Math.min(6,Math.max(0,step))*4,0);
}
const dir=yaw=>[Math.round(Math.cos(yaw*Math.PI/180)),Math.round(Math.sin(yaw*Math.PI/180)),0];
function ends({kind,p,angle}){
 const end=(yaw,z=0)=>K.add(K.add(p,K.mul(dir(yaw),2)),[0,0,z]);
 return [end(angle+180),kind==='Corner'?end(angle+90):end(angle,kind==='Stairs'?4:kind==='Ramp'?2:0)];
}
let tip=[624,-604,116];
for(const tile of path){
 const [a,b]=ends(tile);
 assert(a.every((v,i)=>v===tip[i])||b.every((v,i)=>v===tip[i]),JSON.stringify({tile,a,b,tip}));
 tip=K.len(K.sub(a,tip))===0?b:a;
}
assert.deepEqual(tip,[688,-604,140]);
function member(a,b){
 const d=K.sub(b,a),length=K.len(d);
 assert(length<32 && length>0);
 const o=add(beam,a,0);
 o.transform.rotation=K.quatFromAxes(K.unit(d),Math.abs(d[2])>.1?[0,1,0]:[0,0,1]);
 o.properties.mLength.value=length*100;
 spans.push([a,b]);
}
// The bottom landing clears the power line. Span the ravine from rim to rim.
const data=JSON.parse(fs.readFileSync(root+'../r1/survey/approach.json'));
for(const x of [632,648,676]){
 const probes=data.filter(r=>r.x===x);
 assert(probes.length===3&&probes.every(p=>p.resolved));
 const z=Math.floor(Math.min(...probes.map(r=>r.z/100)));
 assert(probes.every(p=>p.z/100<z+2));
 const top=x===632?114.9:x===648?126.35:138.9;
 add(lib.get('Build_Foundation_Concrete_8x4_C',['10412']),[x,-604,z],0);
 member([x,-604,z+1.8],[x,-604,top]);
 member([x,-605.95,top],[x,-602.05,top]);
}
for(const y of [-605.45,-602.55]){
 member([624,y,115.3],[636,y,115.3]);
 member([636,y,115.3],[648,y,127.3]);
 member([648,y,127.3],[660,y,139.3]);
 member([660,y,139.3],[688,y,139.3]);
 member([648,y,127.3],[674,y,139.3]);
}
const bp=K.makeBlueprint(base,name,objs,[8,1,4],'G3 to R1 / stair and bridge from 116 to 140 m');
const prices={...loadGameData().gameData.buildings};
bp.header.itemCosts=stampCost(objs,prices,lib);
K.fixStructSizes(objs,bp.header.saveVersion);
const w=K.writeBlueprint(bp,out,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
assert.equal(copy.objects.length,objs.length);
const cost=Object.fromEntries(copy.header.itemCosts.map(([ref,n])=>[K.short(ref.pathName),n]));
fs.writeFileSync(root+'../r1/commission/stair.json',JSON.stringify({name,origin,path,spans,cost,bp:"production/F-R1/issue/"+name},null,2)+'\n');
console.log(name,cost,path.length,spans.length);
