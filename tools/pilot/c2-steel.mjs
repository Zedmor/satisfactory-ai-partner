// Steel transfer floor and west access. World metres, +Y south.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {fileURLToPath} from 'node:url';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/c2/',import.meta.url));
const ref=root+'../hm1-live/HUB-Mk2-ASSEMBLED',base=K.loadBlueprint(ref+'.sbp',ref+'.sbpcfg');
const lib=new K.TemplateLib(ROOT+'/downloads',['11103','10412','10013','10327','2475','2654','4047']);
const entity=base.objects.find(o=>K.short(o.typePath)==='Build_Beam_C');
const beam={cls:'Build_Beam_C',entity,comps:base.objects.filter(c=>c.parentEntityName===entity.instanceName)};
const read=k=>JSON.parse(fs.readFileSync(root+k+'.json'));
const {x0,x1,y0,y1,z}=read('project').packages.find(p=>p.id==='F-C2').footprint;
assert.deepEqual([x0,x1,y0,y1,z],[832,856,-752,-648,160]);
const scans=read('survey/bents'),floor=read('survey/upper160');
assert(scans.length===246&&floor.length===624&&[...scans,...floor].every(q=>q.hit===false));
const yy=[...new Set(scans.map(q=>q.y))].sort((a,b)=>a-b);
const fac=new K.Factory(1912300000);
const out='production/F-C2/issue/';
const prices={...loadGameData().gameData.buildings};
if(!prices.Build_CatwalkCorner_C?.buildCost?.length)prices.Build_CatwalkCorner_C=prices.Build_CatwalkStraight_C;
const origin=[844,-700,144],spans=[],objs=[],path=[];
function add(t,p,q){
 const h=fac.clone(t,K.mul(K.sub(p,origin),100),q);
 delete h.e.properties.mBuildTimeStamp;
 objs.push(...h.all);return h.e;
}
function member(a,b,role){
 const d=K.sub(b,a),len=K.len(d);
 assert(len>=.5&&len<32);
 const up=Math.abs(d[2]/len)>.96?[1,0,0]:[0,0,1];
 const axis=K.unit(d);
 const o=add(beam,a,K.quatFromAxes(axis,K.unit(K.cross(up,axis))));
 o.properties.mLength.value=len*100;
 spans.push({p:a,q:b,role});
}
function issue(key,size,label){
 const name='HUB-C2-'+key;
 const bp=K.makeBlueprint(base,name,objs,size,label);
 bp.header.itemCosts=stampCost(objs,prices,lib);
 K.fixStructSizes(objs,bp.header.saveVersion);
 const w=K.writeBlueprint(bp,root+out,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
 assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 assert.equal(copy.objects.length,objs.length);
 const cost=Object.fromEntries(copy.header.itemCosts.map(([v,n])=>[K.short(v.pathName),n]));
 const meta={name,origin,anchor:key==='Stair'?[824,-668,144]:origin,yaw:0,bp:out+name,path,members:spans,entities:objs.filter(o=>o.transform).length,cost};
 fs.writeFileSync(root+'commission/'+key.toLowerCase()+'.json',JSON.stringify(meta,null,1)+'\n');
 console.log(name,meta.entities,cost);
 objs.length=spans.length=path.length=0;
}
const soffit=z-1,cap=soffit-.25;
for (const y of yy)for(const x of [825,863]){
 const side=x===825?1:-1;
 member([x,y,144],[x,y,cap],'post');
 member([x,y,cap],[844,y,cap],'header');
 member([x,y,cap-2.5],[x+side*4,y,cap],'knee');
}
for(const x of [833,855]){
 const stations=[y0,...yy,y1];
 for(let i=1;i<stations.length;i++)member([x,stations[i-1],cap-.48],[x,stations[i],cap-.48],'girder');
}
issue('Frame',[5,13,2],'C2 transfer steel on C1 deck. Base 144 m. No slab.');
origin.splice(0,3,824,-670,144);
function cat(kind,x,y,h,angle){
 const p=[x,y,h];
 add(lib.get('Build_Catwalk'+kind+'_C',['11103']),p,K.quatYaw(angle));
 path.push({kind,p,angle});
}
cat('Straight',822,-660,144,0);
cat('Corner',818,-660,144,180);
for(let i=0;i<4;i++)cat('Stairs',818,-664-4*i,144+4*i,-90);
cat('Corner',818,-680,160,-90);
cat('Straight',822,-680,160,0);
cat('Corner',826,-680,160,0);
cat('Corner',826,-676,160,180);
cat('Straight',830,-676,160,0);
const dir=yaw=>[Math.round(Math.cos(yaw*Math.PI/180)),Math.round(Math.sin(yaw*Math.PI/180)),0];
let tip=[824,-660,144];
for(const {p,kind,angle} of path){
 const end=(a,dz=0)=>K.add(K.add(p,K.mul(dir(a),2)),[0,0,dz]);
 const a=end(angle+180),b=kind==='Corner'?end(angle+90):end(angle,kind==='Stairs'?4:0);
 assert(K.len(K.sub(tip,a))===0||K.len(K.sub(tip,b))===0,JSON.stringify({tip,p,a,b}));
 tip=K.len(K.sub(tip,a))===0?b:a;
}
assert.deepEqual(tip,[832,-676,160]);
for(const d of [-1.4,1.4]){
 const r=[[825,-660+d,143.4],[818-d,-660+d,143.4],[818-d,-662,143.4],[818-d,-678,159.4],[818-d,-680-d,159.4],[826+d,-680-d,159.4],[826+d,-676-d,159.4],[832,-676-d,159.4]];
 for(let i=1;i<r.length;i++)member(r[i-1],r[i],'stringer');
 member([825,-671,154],[818-d,-674,155.4],'brace');
 member([825,-671,cap],[825,-680-d,159.4],'landing');
 member([825,-654,143.4],[818-d,-660+d,143.4],'brace');
}
issue('Stair',[2,4,3],'C1 west door to C2 west gate. Four flights to 160 m.');
