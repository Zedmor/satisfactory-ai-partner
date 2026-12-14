// C3 ore entrance and the two independent feeder posts, in world metres.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('../planner/runs/c3/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(root+'commission/'+k+'.json'));
const survey=read('utility-survey'),site=read('installed');
const prices=loadGameData().gameData.buildings;
const xyz=p=>[p.x,p.y,p.z].map(v=>v/100);
function issue(kit,part,origin,size,description,detail){
 const name='HUB-P1-C3-'+part;
 const {objects,lib,base,members,pads}=kit;
 const bp=K.makeBlueprint(base,name,objects,size,description);
 bp.header.itemCosts=stampCost(objects,prices,lib);
 K.fixStructSizes(objects,bp.header.saveVersion);
 const dir='production/F-C3/issue/';
 const w=K.writeBlueprint(bp,root+dir,name);
 const copy=K.loadBlueprint(w.sbp,w.cfg,name),check=K.checkReferences(copy.objects);
 assert.deepEqual(check.errors,[]);
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 if(detail.runs)assert.equal(check.stats.conveyorLinks,2*(detail.runs.length-1));
 const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
 const entities=copy.objects.filter(o=>o.transform).length;
 const data={name,origin,bp:dir+name,entities,pads,members,cost,...detail};
 fs.writeFileSync(root+'commission/'+part.toLowerCase()+'.json',JSON.stringify(data,null,1)+'\n');
 console.log(name,entities,cost,detail.length);
}
for(const [i,{ground,at,mast,cables}]of survey.poles.entries()){
 assert(mast.every(q=>!q.hit)&&cables.every(c=>c.count>=50&&!c.clash.length&&K.len(K.sub(c.to,at))<90));
 const [x,y,h]=at,z=Math.floor(ground.z/100)-1;
 const origin=[x,y,z-2],center=[x,y,z];
 assert(ground.resolved&&ground.x===x&&ground.y===y&&h-z>9);
 const kit=conveyorKit(root,origin,origin,0,1984000000+i*10000);
 const {add,small,lib,pads,steel}=kit;
 add(small,center);pads.push({center,ground:ground.z/100,small:true});
 steel([x,y,z+2],[x,y,h-7],'mast');
 for(const [u,v]of [[1,0],[0,1]]){
  const tip=d=>[x+d*u,y+d*v,h-7.25];
  steel(tip(-1.6),tip(1.6),'cap');
  for(const d of [-1.6,1.6])steel([x,y,h-10],tip(d),'knee');
 }
 add(lib.get('Build_PowerPoleMk1_C',['10013']),[x,y,h-7]);
 issue(kit,i?'West':'East',origin,[1,1,Math.ceil((h-origin[2])/4)],'C3 / cable mast. Connect both field ends separately.',{at,cables});
}
const a=site.miner.Output0,b=site.ports[0].Input0;
assert(!a.connected&&!b.connected&&Math.abs(a.yaw+90)<.01&&Math.abs(b.yaw-90)<.01);
const start=xyz(a),end=xyz(b),origin=[1304,2,152];
const kit=conveyorKit(root,origin,start,-90,1984200000);
const {add,small,pads,steel,run,lift,poly,line,runs,checked,finish}=kit;
const X=start[0],Y=4,dy=(Y-start[1])*100,dz=170;
const tan=[0,dy,0];
run({points:[[0,0,0],[0,dy,dz]].map(loc=>({loc,arrive:tan,leave:tan}))});
lift(end[2],0);
poly([[end[0],Y,end[2]],end]);
const {tip,length,maxGrade}=finish();
assert(K.len(K.sub(tip,end))<.001&&maxGrade<.48);
const ground=survey.lift[0];
assert(ground.resolved&&ground.x===X&&ground.y===Y);
const pad=[X,Y,Math.floor(ground.z/100)-1];
add(small,pad);pads.push({center:pad,ground:ground.z/100,small:true});
// Two uprights frame the lift with a clear path north in and east out.
for(const s of [-1,1]){
 const x=X+1.8*s;
 steel([x,Y,pad[2]+2],[x,Y,187.95],'column');
 for(const h of [163,171,179,187])steel([x,Y,h],[x,Y-1.75,h],'tie');
}
for(const h of [163,171,179,187])steel([X-1.8,Y-1.75,h],[X+1.8,Y-1.75,h],'tie');
steel([X-1.8,Y,187.95],[1296,Y,187.95],'rack');
steel([X+1.8,Y,180],[1296,Y,187.95],'brace');
issue(kit,'Feed',origin,[6,3,10],'C3 · Iron ore. 518 via west gate, connect dock first.',{start,end,length,maxGrade,line,runs,checked});
