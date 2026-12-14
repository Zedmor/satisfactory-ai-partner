// E1 substructure, continuous girders over the surveyed ridge. Metres, Unreal north = negative Y.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/e1/',import.meta.url));
const src=root+'../hm1-live/HUB-Mk2-ASSEMBLED';
const base=K.loadBlueprint(src+'.sbp',src+'.sbpcfg');
const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327']);
const factory=new K.Factory(1918500000);
const entity=base.objects.find(o=>K.short(o.typePath)==='Build_Beam_C');
const beam={entity,cls:'Build_Beam_C',comps:base.objects.filter(o=>o.parentEntityName===entity.instanceName)};
const foot=lib.get('Build_Foundation_Concrete_8x4_C',['10412']);
const folder=root+'production/F-E1/structure';
fs.mkdirSync(folder,{recursive:true});
const gd=loadGameData().gameData;
const read=n=>JSON.parse(fs.readFileSync(root+n+'.json'));
const probes=[...read('survey/ground'),...read('survey/centres')];
const bounds=read('project').packages.find(p=>p.id==='F-E1').footprint;
assert.deepEqual(bounds,{x0:688,x1:808,y0:-704,y1:-664,z:140});
const height=new Map(probes.map(p=>[[p.x,p.y].join(),p.z/100]));
assert.equal(height.size,171);
assert(probes.every(p=>p.resolved&&p.z<13400));
const ground=(x,y)=>height.get([x,y].join());
const cx=748,cy=-684,origin=[cx,cy,116];
const objects=[],pads=[],members=[],name='E1-Frame';
 function add(t,p,rot=K.quatYaw(0)){
  const h=factory.clone(t,K.mul(K.sub(p,origin),100),rot);
  delete h.e.properties.mBuildTimeStamp;
  objects.push(...h.all);
  return h.e;
 }
 function span(p,q,role){
  const d=K.sub(q,p),l=K.len(d),u=K.unit(d);
  assert(l>=.5 && l<32);
  for(const [x,y,z] of [p,q])assert(Math.abs(x-cx)<=60 && Math.abs(y-cy)<=20 && z>116 && z<139);
  const a=K.unit(K.cross(Math.abs(u[2])>.99?[0,1,0]:[0,0,1],u));
  add(beam,p,K.quatFromAxes(u,a)).properties.mLength.value=100*l;
  members.push({p,q,role});
 }

// Bypass the steep transition at X724–732. The 24 m centre girder
// crosses the break in slope without a footing on its lip.
const xx=[692,708,716,740,756,772,788,804], yy=[-692,-676];
for(const x of xx){
 for(const y of yy){
  const contact=ground(x,y);
  const corners=[-4,4].flatMap(dx=>[-4,4].map(dy=>ground(x+dx,y+dy)));
  const high=Math.max(contact,...corners);
  const z=Math.max(Math.round(contact),Math.ceil(high-1.75));
  assert(z-2<contact && z+2>=high && z-2>=116 && z+2<=134);
  add(foot,[x,y,z]);pads.push({center:[x,y,z],ground:contact,high});
  span([x,y,z+2],[x,y,138.7],'column');
  for(const side of [-1,1])span([x,y,135.2],[x,y+side*5,138.7],'brace');
 }
 for(const side of [-1,1])span([x,cy,138.7],[x,cy+side*20,138.7],'cap');
}
for(const y of yy){
 const grid=[688,...xx,808];
 for(let i=1;i<grid.length;i++){
  const l=grid[i-1],r=grid[i];
  span([l,y,138],[r,y,138],'tie');
  if(r-l>=16)for(const d of [1,-1]){
   const x=d>0?l:r;
   span([x,y,135],[x+d*4,y,138],'brace');
  }
 }
}
for(const y of [-700,-668]){
 for(let j=1;j<xx.length;j++)span([xx[j-1],y,138],[xx[j],y,138],'edge');
}
const bp=K.makeBlueprint(base,name,objects,[15,5,3],'E1 west ridge / complete frame only. Check both slab levels at 139 m.');
 bp.header.itemCosts=stampCost(objects,gd.buildings,lib);
 K.fixStructSizes(objects,bp.header.saveVersion);
 const w=K.writeBlueprint(bp,folder,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
 assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 assert.equal(copy.objects.length,objects.length);
 const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));

const kit={id:'F-E1',name:'E1 ridge frame',bounds,tiles:[{name,origin,cost,sizeM:[120,40,24]}],cost,pads,members};
assert.equal(pads.length,16);
fs.writeFileSync(root+'production/F-E1/frame.json',JSON.stringify(kit,null,1)+'\n');
console.log(pads.length,members.length,cost);
