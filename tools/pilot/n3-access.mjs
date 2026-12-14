// Field release for the P1 southwest approach and the N3 east access span.
// Map coordinates in metres. The pier spacing changes at the two rock shelves.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/n3/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(root+'commission/'+k+'.json'));
const {cells,obs}=read('access-cells'),soil=read('access-center');
const eq=(p,q)=>p.every((v,i)=>v===q[i]);
const exists=p=>cells.some(t=>eq(t,p));
assert.equal(cells.length,82);
assert.equal(soil.length,410);
assert.equal(obs.length,328);
// Only overlap at the existing end rail behind the first tile.
for(const sample of obs.filter(o=>o.hit))assert(sample.kind==='AbstractInstanceManager'&&sample.p[1]===630);
const piers=[2,5,9,11,14,18,22,26,29,33,36,39,43,45,49,53,57,61,63,67,71,74,77,80];
for(let i=1;i<piers.length;i++)assert(piers[i]-piers[i-1]<=4);
const costTotal={};
for(const [section,start,end,origin,dims] of [
 ['South',0,37,[1332,752,84],[7,31,17]],['West',37,82,[1132,880,84],[45,1,17]]]){
 const kit=conveyorKit(root,origin,origin,0,1983100000+start*10000);
 const {base,lib,small,add,steel,objects,members}=kit;
 const pier=lib.get('Build_PillarMiddle_C',['10299']);
 const slab=lib.get('Build_Foundation_Concrete_8x1_C',['10412','11103','10013']);
 const wall=lib.get('Build_SteelWall_8x1_C',['4047']);
 const supports=[],deck=cells.slice(start,end),sides=[];
 for(const [x,y] of deck){
  add(slab,[x,y,147.5]);
  for(const [a,b,yaw]of [[8,0,0],[-8,0,180],[0,8,90],[0,-8,-90]]){
   if(exists([x+a,y+b])||(x===1356&&y+b===624))continue;
   const edge=[x+a/2,y+b/2,148];
   sides.push(edge);
   add(wall,edge,K.quatYaw(yaw));
  }
 }
 for(const i of piers.filter(j=>j>=start&&j<end)){
  const [x,y]=cells[i],q=soil.slice(5*i,5*i+5);
  assert(eq([x,y],q[0]));
  assert(q.every(p=>p[3]==='FGCliffActor'||(p[3]==='LandscapeStreamingProxy'&&p[4])));
  const lo=Math.min(...q.map(p=>p[2])),hi=Math.max(...q.map(p=>p[2]));
  assert(hi-lo<2.1);
  const count=Math.ceil((146.5-lo+.25)/4)-1;
  const bottom=146.5-4*(count+1);
  assert(bottom>=84&&bottom<=lo&&count>=1);
  add(small,[x,y,bottom+2]);
  for(let j=0;j<count;j++)add(pier,[x,y,144.5-4*j]);
  supports.push({i,x,y,lo,hi,bottom,count});
  const axis=y===880||y===672?[0,1]:[1,0];
  const at=(d,a,z)=>[x+d*axis[0]+a*axis[1],y+d*axis[1]+a*axis[0],z];
  steel(at(-3.95,0,146.35),at(3.95,0,146.35),'crosshead');
  for(const sign of [-1,1]){
   steel(at(1.85*sign,0,144),at(3.6*sign,0,146.35),'flange knee');
   const d=sign*6;
   if(exists(at(0,8*sign,148).slice(0,2)) && i!==36){
    steel(at(0,sign*1.8,142.5),at(0,d,146.35),'haunch');
    steel(at(-3.1,d,146.35),at(3.1,d,146.35),'head');
   }
  }
 }
 for(const d of [-2.75,2.75]){
  if(section==='South'){
   steel([1356+d,628,146.75],[1356+d,676,146.75],'stringer');
   steel([1352,672+d,146.75],[1312,672+d,146.75],'stringer');
   steel([1308+d,668,146.75],[1308+d,876,146.75],'stringer');
  }else steel([1312,880+d,146.75],[952,880+d,146.75],'stringer');
 }
 const name='HUB-P1-N3-Access-'+section;
 const bp=K.makeBlueprint(base,name,objects,dims,'P1 to N3 service viaduct / '+section+' / deck elevation 148 m. Keep existing end rail. Survey before use.');
 bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
 K.fixStructSizes(objects,bp.header.saveVersion);
 const path='production/F-N3/issue/';
 const w=K.writeBlueprint(bp,root+path,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
 assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 const roots=copy.objects.filter(o=>o.transform).map(o=>({kind:K.short(o.typePath),xyz:K.add(origin,K.mul(K.tr(o),.01))}));
 const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
 for(const [k,n]of Object.entries(cost))costTotal[k]=(costTotal[k]||0)+n;
 const plan={name,bp:path+name,origin,yaw:0,entities:roots.length,deck,sides,supports,members,roots,cost};
 fs.writeFileSync(root+'commission/viaduct-'+section+'.json',JSON.stringify(plan,null,1)+'\n');
 console.log(name,roots.length,cost);
}
console.log(costTotal);
