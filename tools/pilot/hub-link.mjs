// HM-1 south landing to the near side of the L2 station. Metres, Unreal axes.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {fileURLToPath} from 'node:url';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/hm1-live/',import.meta.url));
const base=K.loadBlueprint(root+'HUB-Mk2-ASSEMBLED.sbp',root+'HUB-Mk2-ASSEMBLED.sbpcfg');
const lib=new K.TemplateLib(ROOT+'/downloads',['11103','10412','10013','10327','2475','2654','4047']);
const entity=base.objects.find(o=>K.short(o.typePath)==='Build_Beam_C');
const beam={cls:'Build_Beam_C',entity,comps:base.objects.filter(c=>c.parentEntityName===entity.instanceName)};
const fac=new K.Factory(1917800000),objs=[],spans=[],path=[];
const name='HUB-Railwalk',origin=[1028,-778,122];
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
cat('Stairs',1010,-758,136,90);
cat('Stairs',1010,-754,140,90);
cat('Corner',1010,-750,144,180);
cat('Ramp',1014,-750,144,0);
for(let x=1018;x<1042;x+=4)cat('Straight',x,-750,146,0);
cat('Corner',1042,-750,146,90);
for(let y=-754;y>-806;y-=4)cat('Straight',1042,y,146,-90);
cat('Corner',1042,-806,146,-90);
cat('Corner',1046,-806,146,90);
const dir=yaw=>[Math.round(Math.cos(yaw*Math.PI/180)),Math.round(Math.sin(yaw*Math.PI/180)),0];
function ends({kind,p,angle}){
 const end=(yaw,z=0)=>K.add(K.add(p,K.mul(dir(yaw),2)),[0,0,z]);
 return [end(angle+180),kind==='Corner'?end(angle+90):end(angle,kind==='Stairs'?4:kind==='Ramp'?2:0)];
}
let tip=[1010,-760,136];
for(const tile of path){
 const [a,b]=ends(tile);
 assert(a.every((v,i)=>v===tip[i])||b.every((v,i)=>v===tip[i]),JSON.stringify({tile,a,b,tip}));
 tip=K.len(K.sub(a,tip))===0?b:a;
}
assert.deepEqual(tip,[1046,-808,146]);
function member(a,b){
 const d=K.sub(b,a),length=K.len(d);
 assert(length<32 && length>0);
 const o=add(beam,a,0);
 o.transform.rotation=K.quatFromAxes(K.unit(d),Math.abs(d[2])>.1?[0,1,0]:[0,0,1]);
 o.properties.mLength.value=length*100;
 spans.push([a,b]);
}
// Steer clear of the F1 trunk at x1021 and keep 4 m between walkway and rail centre.
for(const [x,y,ground,top,axis] of [[1010,-750,122,143.5,1],[1034,-750,125,145.5,1],[1042,-762,125,145.5,0],[1042,-782,123,145.5,0],[1042,-802,122,145.5,0]]){
 member([x,y,ground],[x,y,top]);
 const d=axis?[0,1.95,0]:[1.95,0,0],c=[x,y,top];
 member(K.sub(c,d),K.add(c,d));
}
const bp=K.makeBlueprint(base,name,objs,[6,8,4],'HM-1 / south apron to station / walk north on the west side of the track.');
// FRM getRecipes confirmed Recipe_Catwalk_Turn_C and Recipe_Catwalk_Ramp_C
// use the same two rods and one plate as the straight part.
const prices={...loadGameData().gameData.buildings};
for(const key of ['Build_CatwalkCorner_C','Build_CatwalkRamp_C']){
 if(!prices[key]?.buildCost?.length)prices[key]=prices.Build_CatwalkStraight_C;
}
bp.header.itemCosts=stampCost(objs,prices,lib);
K.fixStructSizes(objs,bp.header.saveVersion);
const w=K.writeBlueprint(bp,root+'issued',name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
assert.equal(copy.objects.length,objs.length);
const cost=Object.fromEntries(copy.header.itemCosts.map(([ref,n])=>[K.short(ref.pathName),n]));
fs.writeFileSync(root+'issued/railwalk.json',JSON.stringify({name,origin,path,spans,cost},null,2)+'\n');
console.log(name,cost,path.length,spans.length);
