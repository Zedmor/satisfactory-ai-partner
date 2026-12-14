// C6/C7 to C8. The centre lines share no mergers so a stalled powder line cannot block cubes.
import {kitAt,issue,root} from './c8-issue.mjs';
import * as K from '../planner/bp-kit.mjs';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const ports=JSON.parse(fs.readFileSync(root+'commission/ports.json')).belts;
const stake=(s,[x,y,z])=>assert(Math.hypot(s.x/100-x,s.y/100-y,s.z/100-z)<.002);
stake(ports.Input0,[1432,137,177]);stake(ports.Input1,[1428,137,177]);stake(ports.Output0,[1430,159.1,177]);
const a=[1450,98,168],b=[1432,168,168];
const feed=kitAt(a,2),out=kitAt(b,3);
feed.branch([1470.5,58.5,177],90);
feed.poly([[1470.5,100,177]]);
feed.poly([[1470.5,125,177],[1451,125,177]]);
feed.poly([[1432,125,177],[1432,137,177]]);
feed.branch([1431.5,96.5,177],90);
feed.poly([[1431.5,114,177],[1428,122,177],[1428,137,177]]);
const rack=(pts,depth)=>{
 for(let i=1;i<pts.length;i++){
  const [x,y]=pts[i-1],[u,v]=pts[i];
  const beam=(a,b,z,w,role)=>feed.steel([x+(u-x)*a,y+(v-y)*a,z],[x+(u-x)*b,y+(v-y)*b,w],role);
  beam(0,1,176.2,176.2,'carrier');
  beam(0,1,depth,depth,'chord');
  const n=2*Math.ceil(Math.hypot(x-u,y-v)/11);
  for(let k=0;k<n;k++)beam(k/n,(k+1)/n,k%2?176.2:depth,k%2?depth:176.2,'web');
 }
};
rack([[1470.5,68],[1470.5,125],[1432,125],[1432,128]],173.5);
rack([[1431.5,112],[1431.5,114],[1428,122],[1428,128]],174);
for(const [x,y] of [[1450,125],[1438,125]]){
 feed.steel([x,y,173.5],[x,130,174.6],'bracket');
 feed.steel([x,y,176.2],[x,128,174.6],'bracket');
}
feed.steel([1470.5,125,173.5],[1451,130,174.6],'bracket');
out.add(out.lib.get('Build_Foundation_Concrete_8x1_C',['4047']),[1432,172,175.5]);
for(const x of [1429,1435])out.steel([x,164,169],[x,175.5,174.7],'bracket');
const box=out.add(out.lib.get('Build_StorageContainerMk2_C',['10013']),[1430,168,176]);
K.emptyInventories(box);
out.branch([1430,159.1,177],90);
out.poly([[1430,164,177]]);
K.connect(out.finish().last,'ConveyorAny1',box,'Input0');
issue(feed,'Feed',a,[6,11,3]);
issue(out,'Dispatch',b,[2,3,3]);
fs.writeFileSync(root+'commission/axis.json',JSON.stringify({feed:feed.checked,dispatch:out.checked}));
