// C6 ore entrance on the surveyed frame, in world metres.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('../planner/runs/c6-powder/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(root+'commission/'+k+'.json'));

const prices=loadGameData().gameData.buildings;
const xyz=p=>[p.x,p.y,p.z].map(v=>v/100);
function issue(kit,part,origin,size,description,detail){
 const name='HUB-P1-C6-'+part;
 const {objects,lib,base,members,pads}=kit;
 const bp=K.makeBlueprint(base,name,objects,size,description);
 bp.header.itemCosts=stampCost(objects,prices,lib);
 K.fixStructSizes(objects,bp.header.saveVersion);
 const dir='production/F-C6/issue/';
 const w=K.writeBlueprint(bp,root+dir,name);
 const copy=K.loadBlueprint(w.sbp,w.cfg,name),check=K.checkReferences(copy.objects);
 assert.deepEqual(check.errors,[]);
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 if(detail.runs)assert.equal(check.stats.conveyorLinks,2*(detail.runs.length-1));
 const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
 const entities=copy.objects.filter(o=>o.transform).length;
 const roots=copy.objects.filter(o=>o.transform).map(o=>({kind:K.short(o.typePath),xyz:K.add(origin,K.mul(K.tr(o),.01))}));
 const data={name,origin:K.add(origin,[-3,-1,0]),modelOrigin:origin,yaw:0,roots,bp:dir+name,entities,pads,members,cost,...detail};
 fs.writeFileSync(root+'commission/'+part.toLowerCase()+'.json',JSON.stringify(data,null,1)+'\n');
 console.log(name,entities,cost,detail.length);
}
const mine=read('mine'),dock=read('docks').find(d=>d.xyz.x===146150);
const start=xyz(mine.belt.Output0),end=xyz(dock.sockets.Input0);
assert.deepEqual(end,[1461.5,50.5,177]);
assert.equal(mine.belt.Output0.yaw,180);
assert(!dock.sockets.Input0.connected && dock.sockets.Output1.connected);
const [X,,H]=end,Y=start[1],origin=[1516,92,124];
const kit=conveyorKit(root,origin,start,180,1984500000);
const {poly,run,lift,steel,add,small,pads,line,runs,checked,finish}=kit;
const low=164,high=169,turn=34;
// Keep the long run under both W1 feed lines. Smooth transition with
// horizontal end tangents before the bridge across the steep slope.
poly([[1561,Y,start[2]]]);
lift(low,180);
poly([[1538,Y,low]]);
poly([[1508,Y,low]]);
const dx=-16;
run({points:[0,1].map(i=>({loc:[100*i*dx,0,100*i*(high-low)],arrive:[dx*100,0,0],leave:[dx*100,0,0]}))});
poly([[X,Y,high],[X,136,high]]);
poly([[X,108,high]]);
poly([[X,76,high]]);
poly([[X,turn,high]]);
lift(H,90);
poly([end]);
const {tip,length,maxGrade}=finish();
assert(K.len(K.sub(tip,end))<.0001 && maxGrade<.48 && runs.length===11);
const profiles=[...read('rack-1'),...read('rack-2')];
function bearing(x,y){
 const row=profiles.find(a=>a[0][0]===x&&a[0][1]===y);
 const ground=row[0][2], z=Math.floor(Math.max(...row.map(v=>v[2]))*4+.5)/4-1.65;
 assert(row.length===5&&row.every(p=>p[4]&&p[3]==='LandscapeStreamingProxy'&&p[2]>z-.01&&p[2]<z+2));
 const center=[x,y,z];add(small,center);pads.push({center,ground,small:true});return z+2;
}
for(const [x,y,top,south] of [[1561,Y,163,false],[X,turn,H-1,true]]){
 const bottom=bearing(x,y);
 const at=(d,z)=>south?[x+d,y,z]:[x,y+d,z];
 for(const side of [-1.6,1.6]){
   steel([x,y,bottom],at(side,bottom),'base');
   steel(at(side,bottom),at(side,top),'lift-frame');
 }
 const saddle=d=>south?[x+d,y+1.65,top]:[x-1.65,y+d,top];
 for(const d of [-1.6,1.6])steel(at(d,top),saddle(d),'tie');
 steel(saddle(-1.6),saddle(1.6),'lift-cradle');
 if(south){
  for(const z of [166,172,176]){
   for(const s of [-1.6,1.6])steel(at(s,z),[x+s,y-1.6,z],'tie');
   steel([x-1.6,y-1.6,z],[x+1.6,y-1.6,z],'tie');
  }
 }
}
for(const [x,y,h,alongX] of [[1538,Y,163,true],[1508,Y,163,true],[1492,Y,168,true],[X,Y,168,false],
   ...[136,124,108,92,76,64,52].map(y=>[X,y,168,false])]){
 const base=bearing(x,y);
 steel([x,y,base],[x,y,h],'column');
 const v=(u,d=0)=>alongX?[x+d,y+u,h]:[x+u,y+d,h];
 steel(v(-1.5),v(1.5),'traverse');
 for(const d of [-1,1]){
   if(x===X && y===Y && d===1)continue;
   const w=Math.min(3,(h-base)*.65);
   if(!(x===1492&&d===1))steel([x,y,h-w],v(0,d*w),'knee');
 }
}
for(const d of [-.65,.65]){
 steel([1559.35,Y+d,163],[1508,Y+d,163],'stringer');
 let last=[1508,Y+d,163];
 for(let i=1;i<=8;i++){
   const t=i/8, p=[1508+t*dx,Y+d,163+5*t*t*(3-2*t)];
   steel(last,p,'stringer');last=p;
 }
 steel([1492,Y+d,168],[X,Y+d,168],'stringer');
 steel([X+d,Y,168],[X+d,turn+1.65,168],'stringer');
 steel([X+d,turn+1.65,H-1],[X+d,43.9,H-1],'stringer');
}
// Truss webs under the three long spans.
for(const [a,b,z] of [[1561,1538,163],[1538,1508,163],[1492,X,168]]){
 const row=a===1561?Y+1.6:Y;
 if(a===1561)steel([b,Y,z-3],[b,row,z-3],'tie');
 steel([a,row,z-3],[b,row,z-3],'chord');
 for(let i=0;i<6;i++){
   const knot=j=>[a+(b-a)*j/6,row,z-(j%2?3:0)];
   steel(knot(i),knot(i+1),'web');
 }
}
issue(kit,'Feed',origin,[15,16,14],'C6 · 514 west outlet to ST-101, Mk.3. Join the receiver first.',{start,end,length,maxGrade,line,runs,checked});
