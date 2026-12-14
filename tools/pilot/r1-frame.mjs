// R1 substructure, 8 independent 40 x 24 m surveyed Mk.2 frames. Metres, Unreal north = negative Y.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/r1/',import.meta.url));
const src=root+'../hm1-live/HUB-Mk2-ASSEMBLED';
const base=K.loadBlueprint(src+'.sbp',src+'.sbpcfg');
const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327']);
const factory=new K.Factory(1918400000);
const entity=base.objects.find(o=>K.short(o.typePath)==='Build_Beam_C');
const beam={entity,cls:'Build_Beam_C',comps:base.objects.filter(o=>o.parentEntityName===entity.instanceName)};
const foot=lib.get('Build_Foundation_Concrete_8x4_C',['10412']);
const folder=root+'production/F-R1/structure';
fs.mkdirSync(folder,{recursive:true});
const gd=loadGameData().gameData;
const read=n=>JSON.parse(fs.readFileSync(root+n+'.json'));
const probes=read('survey/ground');
const bounds=read('project').packages.find(p=>p.id==='F-R1').footprint;
assert.deepEqual(bounds,{x0:688,x1:848,y0:-608,y1:-560,z:140});
const height=new Map(probes.map(p=>[[p.x,p.y].join(),p.z/100]));
assert(height.size===267 && probes.every(p=>p.resolved && p.z<13400));
const revised=fs.existsSync(root+'survey/south-inset.json');
if(revised){
 const extra=read('survey/south-inset');
 assert(extra.length===15&&extra.every(p=>p.resolved && Math.abs((p.sampledX??p.x)-p.x)<=.25));
 for(const p of extra)height.set([p.x,p.y].join(),p.z/100);
}
const ground=(x,y)=>height.get([x,y].join());
const kit={id:'F-R1',name:'R1 surveyed support frames',bounds,tiles:[],cost:{},pads:[],members:[]};
for(let row=0;row<2;row++)for(let col=0;col<4;col++){
 const inset=revised && row===1 && col===2;
 const name='R1-Frame-'+('NS'[row])+(col+1)+(inset?'-Inset':''),cx=708+40*col,cy=-596+24*row;
 const origin=[cx,cy,116],objects=[],pads=[],members=[];
 function add(t,p,rot=K.quatYaw(0)){
  const h=factory.clone(t,K.mul(K.sub(p,origin),100),rot);
  delete h.e.properties.mBuildTimeStamp;
  objects.push(...h.all);
  return h.e;
 }
 function span(p,q,role){
  const d=K.sub(q,p),l=K.len(d),u=K.unit(d);
  assert(l>=.5 && l<32);
  for(const [x,y,z] of [p,q])assert(Math.abs(x-cx)<=20 && Math.abs(y-cy)<=12 && z>116 && z<139);
  const a=K.unit(K.cross(Math.abs(u[2])>.99?[0,1,0]:[0,0,1],u));
  add(beam,p,K.quatFromAxes(u,a)).properties.mLength.value=100*l;
  members.push({p,q,role});
 }
 const xx=[cx-16,cx,cx+16], yy=[cy-8,cy+(inset?4:8)];
 for(const x of xx){
  for(const y of yy){
   const contact=ground(x,y);
   const high=Math.max(contact,...[-4,4].flatMap(dx=>[-4,4].map(dy=>ground(x+dx,y+dy))));
   const z=Math.max(Math.round(contact),Math.ceil(high-1.75));
   assert(z-2<contact && z+2>=high && z-2>=116 && z+2<135);
   add(foot,[x,y,z]);pads.push({center:[x,y,z],ground:contact,high});
   span([x,y,z+2],[x,y,138.7],'column');
   for(const side of [-1,1]){
    const reach=inset&&y>cy&&side===1?6:3;
    span([x,y,135.5],[x,y+reach*side,138.7],'brace');
   }
  }
  span([x,cy-12,138.7],[x,cy+12,138.7],'cap');
 }
 for(const y of [cy-8,cy+8]){
  for(const side of [-1,1]){
   span([cx,y,138.1],[cx+20*side,y,138.1],'tie');
   span([cx+16*side,inset&&y>cy?cy+4:y,135.1],[cx+13*side,y,138.1],'brace');
  }
 }
 const bp=K.makeBlueprint(base,name,objects,[5,3,3],'R1 support / '+name+' / survey datum '+origin.join(' ')+' / verify anchor in preview');
 bp.header.itemCosts=stampCost(objects,gd.buildings,lib);
 K.fixStructSizes(objects,bp.header.saveVersion);
 const w=K.writeBlueprint(bp,folder,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
 assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 assert.equal(copy.objects.length,objects.length);
 const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
 for(const [key,n]of Object.entries(cost))kit.cost[key]=(kit.cost[key]??0)+n;
 kit.tiles.push({name,origin,cost,sizeM:[40,24,24]});
 kit.pads.push(...pads);kit.members.push(...members);
}
assert.equal(kit.pads.length,48);
assert.equal(new Set(kit.pads.map(p=>p.center.slice(0,2).join())).size,48);
fs.writeFileSync(root+'production/F-R1/frame.json',JSON.stringify(kit,null,1)+'\n');
console.log(kit.pads.length,kit.members.length,kit.cost);
