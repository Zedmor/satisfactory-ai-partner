// E1 east gate to C1 west service door. Metres, Unreal axes.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {fileURLToPath} from 'node:url';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/hm1-live/',import.meta.url));
const base=K.loadBlueprint(root+'HUB-Mk2-ASSEMBLED.sbp',root+'HUB-Mk2-ASSEMBLED.sbpcfg');
const out=root+'../c1/production/F-C1/issue/';
const lib=new K.TemplateLib(ROOT+'/downloads',['11103','10412','10013','10327','2475','2654','4047']);
const entity=base.objects.find(o=>K.short(o.typePath)==='Build_Beam_C');
const beam={cls:'Build_Beam_C',entity,comps:base.objects.filter(c=>c.parentEntityName===entity.instanceName)};
const fac=new K.Factory(1904740000),objs=[],spans=[],path=[];
const name='HUB-C1-Stair',origin=[816,-688,120];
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
cat('Straight',810,-700,140,0);
cat('Corner',814,-700,140,0);
cat('Stairs',814,-696,140,90);
for(let y=-692;y<=-680;y+=4)cat('Straight',814,y,144,90);
cat('Corner',814,-676,144,180);
for(let x=818;x<=822;x+=4)cat('Straight',x,-676,144,0);
const dir=yaw=>[Math.round(Math.cos(yaw*Math.PI/180)),Math.round(Math.sin(yaw*Math.PI/180)),0];
function ends({kind,p,angle}){
 const end=(yaw,z=0)=>K.add(K.add(p,K.mul(dir(yaw),2)),[0,0,z]);
 return [end(angle+180),kind==='Corner'?end(angle+90):end(angle,kind==='Stairs'?4:kind==='Ramp'?2:0)];
}
let tip=[808,-700,140];
for(const tile of path){
 const [a,b]=ends(tile);
 assert(a.every((v,i)=>v===tip[i])||b.every((v,i)=>v===tip[i]),JSON.stringify({tile,a,b,tip}));
 tip=K.len(K.sub(a,tip))===0?b:a;
}
assert.deepEqual(tip,[824,-676,144]);
function member(a,b){
 const d=K.sub(b,a),length=K.len(d);
 assert(length<32 && length>0);
 const o=add(beam,a,0);
 o.transform.rotation=K.quatFromAxes(K.unit(d),Math.abs(d[2])>.1?[1,0,0]:[0,0,1]);
 o.properties.mLength.value=length*100;
 spans.push([a,b]);
}
const pads=[];
const points=JSON.parse(fs.readFileSync(root+'../c1/commission/stair-ground.json'));
for(const [y,z]of [[-700,138.9],[-676,142.9]]){
 const a=points.filter(o=>Math.abs(o.y-y)<=2);
 assert(a.length===5&&a.every(o=>o.resolved&&o.z>12200&&o.z<12600));
 const center=[814,y,124];
 add(lib.get('Build_Foundation_Concrete_8x4_C',['10412']),center,0);
 pads.push({center,ground:a.find(o=>o.y===y&&o.x===814).z/100});
 member([814,y,125.8],[814,y,z]);
 member([812.05,y,z],[815.95,y,z]);
}
for(const t of [-1.45,1.45]){
 const rail=[[808,-700+t,139.3],[814-t,-700+t,139.3],[814-t,-698,139.3],[814-t,-694,143.3],[814-t,-676+t,143.3],[824,-676+t,143.3]];
 for(let i=1;i<rail.length;i++)member(rail[i-1],rail[i]);
 member([814,-700,131],[814-t,-692,143.3]);
 member([814,-676,134],[814-t,-682,143.3]);
}
const clearance=Math.min(...path.map(t=>t.p[1]+712.5-2));
assert(clearance>10);
const bp=K.makeBlueprint(base,name,objs,[2,4,7],'E1 east gate to C1. Floor 140 to 144 m');
const prices={...loadGameData().gameData.buildings};
if(!prices.Build_CatwalkCorner_C?.buildCost?.length)prices.Build_CatwalkCorner_C=prices.Build_CatwalkStraight_C;
bp.header.itemCosts=stampCost(objs,prices,lib);
K.fixStructSizes(objs,bp.header.saveVersion);
const w=K.writeBlueprint(bp,out,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
assert.equal(copy.objects.length,objs.length);
const cost=Object.fromEntries(copy.header.itemCosts.map(([ref,n])=>[K.short(ref.pathName),n]));
fs.writeFileSync(root+'../c1/commission/stair.json',JSON.stringify({name,origin,anchor:origin,path,spans,pads,clearance,cost,bp:"production/F-C1/issue/"+name},null,2)+'\n');
console.log(name,cost,path.length,spans.length);
