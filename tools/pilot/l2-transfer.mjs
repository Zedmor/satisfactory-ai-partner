// Freight interface packages. Install the receiving path before releasing any cargo.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/l2-live/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(folder+k+'.json'));
const ports={...read('freight-ports'),...read('cu-candidates')};
function point(id,port,dir){
 const actor=Object.keys(ports).find(a=>a.endsWith(id));
 const socket=ports[actor][port];
 assert(socket.direction===dir && !socket.connected);
 return {actor,port,xyz:['x','y','z'].map(a=>socket[a]/100),yaw:socket.yaw};
}
function issue(id,name,origin,dim,kit,src,dst,note,extra={}){
 const {base,objects,pads,members,runs,lib,checked,line}=kit;
 const {tip,maxGrade,length}=kit.finish();
 assert(K.len(K.sub(runs[0].from,src.xyz))<.001);
 assert(K.len(K.sub(tip,dst.xyz))<.001);
 assert(maxGrade<=.45);
 const bp=K.makeBlueprint(base,name,objects,dim,note);
 bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
 K.fixStructSizes(objects,bp.header.saveVersion);
 const w=K.writeBlueprint(bp,folder,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
 const check=K.checkReferences(copy.objects);
 assert.deepEqual(check.errors,[]);
 assert.equal(check.stats.conveyorLinks,2*(runs.length-(extra.merger?0:1)));
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 assert.equal(copy.objects.length,objects.length);
 const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
 const entities=copy.objects.filter(o=>o.transform).length;
 const bounds={};
 for(const o of copy.objects.filter(o=>o.transform)){
  const part=bounds[K.short(o.typePath)]??={n:0,v:[]};
  part.n++;
  K.tr(o).forEach((v,i)=>{
   const m=v/100+origin[i];
   part.v[2*i]=Math.min(part.v[2*i]??Infinity,m);part.v[2*i+1]=Math.max(part.v[2*i+1]??-Infinity,m);
  });
 }
 console.log(name,entities,runs.length,length,cost);
 fs.writeFileSync(folder+id+'.json',JSON.stringify({name,origin,entities,src,dst,pads,members,line,runs,checked,length,cost,bounds,...extra},null,1)+'\n');
}
{
 const src=point('79693','Output1',1),dst=point('67246','Input0',0);
 const origin=[1030,-778,128];
 const kit=conveyorKit(folder,origin,src.xyz,180,1973600000,4);
 const {add,small,pads,steel,run,poly,lift}=kit;
 // Radius 2 m turn off the high outlet. A straight belt would meet the HM-1 facade.
 const bend=800*Math.tan(Math.PI/8);
 run({points:[{loc:[0,0,0],arrive:[-1,0,0],leave:[-bend,0,0]},
   {loc:[-200,200,0],arrive:[0,bend,0],leave:[0,1950,0]},
   {loc:[-200,4100,0],arrive:[0,1950,0],leave:[0,1,0]}]});
 poly([[1034,-744,151]]);
 lift(137,180);
 poly([[1024,-744,137],dst.xyz]);
 for(const y of [-804,-796,-788,-780,-772]){
  steel([1032,y,150],[1035.25,y,150],'wall arm');
  steel([1032,y,148.35],[1034,y,150],'knee');
 }
 for(const [x,y,z,ground]of [[1034,-744,136,130.1],[1024,-744,136,129.60]]){
  const center=[x,y,Math.floor(ground)-1];
  add(small,center);pads.push({small:true,center,ground});
  steel([x,y,center[2]+2],[x,y,z],'column');
  steel([x-1.5,y,z],[x+1.5,y,z],'crosshead');
 }
 steel([1024,-744,136],[1034,-744,136],'lower gantry');
 steel([1034,-772,150],[1034,-745,150],'upper gantry');
 steel([1034,-772,147.8],[1034,-763,150],'knee');
 issue('hm-return','HUB-L2-Receipt',origin,[2,10,6],kit,src,dst,'HM-1 / Aluminum receipt. Upper rail outlet to lower sorting inlet. Inspect return car before opening.');
}
{
 const src=point('19594','Output1',1),other=point('19493','Output1',1),dst=point('79688','Input1',0);
 const origin=[1356,552,128];
 const kit=conveyorKit(folder,origin,src.xyz,90,1974100000,4);
 const {add,merge,steel,poly,lift,branch,finish}=kit;
 const merger=[1398.75,560,133];
 const m=add(merge,merger,K.quatYaw(180));
 poly([[1398.75,559,133]]);
 K.connect(finish().last,'ConveyorAny1',m,'Input2');
 branch(other.xyz,90);
 poly([[1411.5,560,133],[1399.75,560,133]]);
 K.connect(finish().last,'ConveyorAny1',m,'Input1');
 branch([1397.75,560,133],180);
 poly([[1392,560,133]]);
 K.connect(m,'Output1',finish().last,'ConveyorAny0');
 lift(151,180);
 poly([[1364,560,151]]);
 poly([[1336,560,151]]);
 lift(188.2,180);
 poly([[1299,560,188.2],dst.xyz]);
 // Low loading ledge and independent steel bents tied into the south frame.
 for(const x of [1392,1398.75,1411.5]){
  steel([x,555.9,130.35],[x,560,132],'ledge brace');
  steel([x,555.8,132],[x,561.25,132],'cantilever');
 }
 steel([1392,560,132],[1411.5,560,132],'apron');
 for(const x of [1384,1364,1348,1336]){
  steel([x,555.85,143],[x,560,143],'wall tie');
  steel([x,556,136],[x,560,143],'bracket');
  steel([x,560,143],[x,560,150],'pier');
  steel([x,558.5,150],[x,561.5,150],'crosshead');
 }
 steel([1392,560,150],[1336,560,150],'dispatch gantry');
 for(const x of [1300,1312,1324]){
  steel([x,558.4,183.2],[x,558.4,187.2],'hanger');
  steel([x,558.4,187.2],[x,561,187.2],'head');
 }
 steel([1335,560,187.2],[1299,560,187.2],'platform gantry');
 steel([1299,560,187.2],[1299,567.8,187.2],'platform arm');
 issue('p1-send','HUB-P1-Dispatch',origin,[16,6,16],kit,src,dst,
   'P1 / upper loading port. One way to Hamburg. Connect dock before buffers.',{merger,other});
}
{
 const src=point('79685','Output1',1),dst=point('19595','Input0',0);
 const origin=[1332,540,128];
 const kit=conveyorKit(folder,origin,src.xyz,-90,1974400000,4);
 const {steel,poly,lift}=kit;
 poly([[1277,552,188.2],[1304,552,188.2]]);
 poly([[1344,552,188.2]]);
 lift(154,0);
 poly([[1387.75,552,154],[1387.75,540,154]]);
 poly([[1387.75,511,154]]);
 lift(133,90);
 poly([dst.xyz]);
 // Both ends of the north lift face south. Its low belt enters the open bay.
 for(const x of [1277,1296,1316,1336]){
  const floor=x===1277?164:144;
  steel([x,552,floor],[x,552,187.2],'high pier');
  steel([x,549,floor],[x,552,floor+12],'pier brace');
  steel([x,550,187.2],[x,554,187.2],'head');
 }
 steel([1277,567.8,187.2],[1277,552,187.2],'dock arm');
 steel([1277,552,187.2],[1343,552,187.2],'high gantry');
 for(const x of [1344,1364,1387.75]){
  steel([x,552,x>=1368?148:144],[x,552,153],'lower pier');
  steel([x,550.5,153],[x,553.5,153],'head');
 }
 steel([1344,552,153],[1387.75,552,153],'lower gantry');
 steel([1387.75,552,153],[1387.75,512,153],'north gantry');
 for(const y of [536,520])steel([1387.75,y,148],[1387.75,y,153],'north pier');
 steel([1387.75,516,132],[1387.75,510,132],'lift beam');
 steel([1387.75,516,130.5],[1387.75,511,132],'knee');
 issue('p1-copper-feed','HUB-P1-Copper',origin,[16,8,16],kit,src,dst,
   'P1 / copper receipt. Unload car 1 into the north copper buffer only.');
}
{
 const src=point('00535','Output2',1),dst=point('79696','Input1',0);
 const origin=[816,-896,84],y=src.xyz[1],h=151;
 const kit=conveyorKit(folder,origin,src.xyz,0,1974900000,1);
 const {add,pads,small,steel,poly,lift,run}=kit;
 poly([[src.xyz[0]+4,y,src.xyz[2]]]);
 lift(h,0);
 const bearings=[...read('cu-pads').filter(s=>![620,826].includes(s.x)),...read('cu-candidates-pads').filter(s=>[636,824].includes(s.x))].sort((a,b)=>a.x-b.x);
 for(const s of bearings){
  assert(s.resolved);
  const ground=s.z/100,x=s.x,base=x===636?124:Math.floor(ground)-1;
  const center=[x,s.y,base];
  add(small,center);pads.push({center,small:true,ground});
  steel([x,s.y,base+2],[x,s.y,150],'pier');
  steel([x,y-1.5,150],[x,s.y+1.5,150],'cap');
  if(s.y-y>1)steel([x,s.y,145],[x,y,150],'outrigger');
  if(x!==1034)poly([[x,y,h]]);
 }
 for(const [x0,x1] of [[src.xyz[0]+5,636],[646,685],[685,730]]){
  steel([x0,y,150],[x1,y,150],'long span');
  steel([x1,y,146],[x1-9,y,150],'knee');
 }
 poly([[1034,y,h],[1034,-940,h]]);
 poly([[1034,-888,h]]);
 for(const yy of [-932,-908,-884,-860,-844]){
  steel([1032,yy,150],[1035.25,yy,150],'wall arm');
  steel([1032,yy,148.35],[1034,yy,150],'knee');
 }
 const bend=800*Math.tan(Math.PI/8);
 run({points:[{loc:[0,0,0],arrive:[0,1,0],leave:[0,2550,0]},
   {loc:[0,5100,0],arrive:[0,2550,0],leave:[0,bend,0]},
   {loc:[200,5300,0],arrive:[bend,0,0],leave:[1,0,0]}]});
 issue('cu-line','HUB-L2-Copper',origin,[56,17,18],kit,src,dst,
   'Hamburg / copper feed from the free east branch. Open after commissioning the loading port.');
}
