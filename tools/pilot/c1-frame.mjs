// C1 substructure, continuous girders over the surveyed ridge. Metres, Unreal north = negative Y.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/c1/',import.meta.url));
const src=root+'../hm1-live/HUB-Mk2-ASSEMBLED';
const base=K.loadBlueprint(src+'.sbp',src+'.sbpcfg');
const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327']);
const factory=new K.Factory(1918900000);
const entity=base.objects.find(o=>K.short(o.typePath)==='Build_Beam_C');
const beam={entity,cls:'Build_Beam_C',comps:base.objects.filter(o=>o.parentEntityName===entity.instanceName)};
const foot=lib.get('Build_Foundation_Concrete_8x4_C',['10412']);
const folder=root+'production/F-C1/structure';
fs.mkdirSync(folder,{recursive:true});
const gd=loadGameData().gameData;
const read=n=>JSON.parse(fs.readFileSync(root+n+'.json'));
const probes=[...read('ridge').filter(p=>p.y>=-752&&p.y<=-648),...read('north').filter(p=>p.y===-752),...read('survey/centres')];
const bounds=read('project').packages.find(p=>p.id==='F-C1').footprint;
assert.deepEqual(bounds,{x0:824,x1:864,y0:-752,y1:-648,z:144});
const height=new Map(probes.map(p=>[[p.x,p.y].join(),p.z/100]));
assert.equal(height.size,149);
assert(probes.every(p=>(p.resolved||p.kind==='InstancedFoliageActor')&&p.z<14000));
const ground=(x,y)=>height.get([x,y].join());
const cx=844,cy=-700,origin=[cx,cy,112];
const objects=[],pads=[],members=[],name='C1-Frame';
 function add(t,p,rot=K.quatYaw(0)){
  const h=factory.clone(t,K.mul(K.sub(p,origin),100),rot);
  delete h.e.properties.mBuildTimeStamp;
  objects.push(...h.all);
  return h.e;
 }
 function span(p,q,role){
  const d=K.sub(q,p),l=K.len(d),u=K.unit(d);
  assert(l>=.5 && l<32);
  for(const [x,y,z] of [p,q])assert(Math.abs(x-cx)<=20 && Math.abs(y-cy)<=52 && z>112 && z<143);
  const a=K.unit(K.cross(Math.abs(u[2])>.99?[0,1,0]:[0,0,1],u));
  add(beam,p,K.quatFromAxes(u,a)).properties.mLength.value=100*l;
  members.push({p,q,role});
 }

// Keep the first row off the northern drop. Two stringers, crossheads and knee braces.
const xx=[836,852],yy=[-740,-724,-708,-692,-676,-660];
for(const y of yy){
 for(const x of xx){
  const contact=ground(x,y);
  const corners=[-4,4].flatMap(dx=>[-4,4].map(dy=>ground(x+dx,y+dy)));
  const high=Math.max(contact,...corners);
  const z=Math.max(Math.round(contact),Math.ceil(high-1.75));
  assert(z-2<contact && z+2>=high && z-2>=112 && z+2<=138,JSON.stringify({x,y,contact,high,z}));
  add(foot,[x,y,z]);pads.push({center:[x,y,z],ground:contact,high});
  span([x,y,z+2],[x,y,142.7],'column');
  for(const d of [-1,1])span([x,y,139.2],[x+d*5,y,142.7],'brace');
 }
 for(const d of [-1,1])span([cx,y,142.7],[cx+d*20,y,142.7],'cap');
}
for(const x of [...xx,828,860]){
 const grid=[-752,...yy,-648];
 for(let i=1;i<grid.length;i++){
  const l=grid[i-1],r=grid[i];
  span([x,l,142],[x,r,142],xx.includes(x)?'tie':'edge');
  if(xx.includes(x))for(const u of [l,r])if(yy.includes(u))
   span([x,u,139],[x,u+(u===l?4:-4),142],'brace');
 }
}
const bp=K.makeBlueprint(base,name,objects,[5,13,4],'C1 west ridge / complete frame only. Check both slab levels at 143 m.');
 bp.header.itemCosts=stampCost(objects,gd.buildings,lib);
 K.fixStructSizes(objects,bp.header.saveVersion);
 const w=K.writeBlueprint(bp,folder,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
 assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 assert.equal(copy.objects.length,objects.length);
 const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));

const kit={id:'F-C1',name:'C1 ridge frame',bounds,tiles:[{name,origin,cost,sizeM:[40,104,32]}],cost,pads,members};
assert.equal(pads.length,12);
fs.writeFileSync(root+'production/F-C1/frame.json',JSON.stringify(kit,null,1)+'\n');
console.log(pads.length,members.length,cost);
