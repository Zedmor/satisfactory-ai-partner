// C5 ore entrance and the two independent feeder posts, in world metres.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('../planner/runs/c5-sheets/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(root+'commission/'+k+'.json'));
const poles=read('poles');
const prices=loadGameData().gameData.buildings;
const xyz=p=>[p.x,p.y,p.z].map(v=>v/100);
function issue(kit,part,origin,size,description,detail){
 const name='HUB-P1-C5-'+part;
 const {objects,lib,base,members,pads}=kit;
 const bp=K.makeBlueprint(base,name,objects,size,description);
 bp.header.itemCosts=stampCost(objects,prices,lib);
 K.fixStructSizes(objects,bp.header.saveVersion);
 const dir='production/F-C5/issue/';
 const w=K.writeBlueprint(bp,root+dir,name);
 const copy=K.loadBlueprint(w.sbp,w.cfg,name),check=K.checkReferences(copy.objects);
 assert.deepEqual(check.errors,[]);
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 if(detail.runs)assert.equal(check.stats.conveyorLinks,2*(detail.runs.length-1));
 const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
 const entities=copy.objects.filter(o=>o.transform).length;
 const roots=copy.objects.filter(o=>o.transform).map(o=>({kind:K.short(o.typePath),xyz:K.add(origin,K.mul(K.tr(o),.01))}));
 const data={name,origin:part==="Feed"?K.add(origin,[-1,-2,0]):origin,modelOrigin:origin,yaw:0,roots,bp:dir+name,entities,pads,members,cost,...detail};
 fs.writeFileSync(root+'commission/'+part.toLowerCase()+'.json',JSON.stringify(data,null,1)+'\n');
 console.log(name,entities,cost,detail.length);
}
for(const [i,{profiles,at,axis:mast,cables}]of poles.entries()){
 const ground={x:profiles[0][0],y:profiles[0][1],z:profiles[0][2]*100,resolved:profiles.every(p=>p[4]&&p[3]==='LandscapeStreamingProxy')};
 assert(mast.length>40&&mast.every(q=>!q.hit)&&cables.every(c=>c.samples.length>=20&&c.samples.every(q=>!q.hit)&&K.len(K.sub(c.to,at))<90));
 const [x,y,h]=at,z=Math.floor(Math.max(...profiles.map(p=>p[2])))-1;
 const origin=[x,y,z-2],center=[x,y,z];
 assert(ground.resolved&&ground.x===x&&ground.y===y&&h-z>9);
 const kit=conveyorKit(root,origin,origin,0,1983100000+i*10000);
 const {add,small,lib,pads,steel}=kit;
 add(small,center);pads.push({center,ground:ground.z/100,small:true});
 steel([x,y,z+2],[x,y,h-7],'mast');
 for(const [u,v]of [[1,0],[0,1]]){
  const tip=d=>[x+d*u,y+d*v,h-7.25];
  steel(tip(-1.6),tip(1.6),'cap');
  for(const d of [-1.6,1.6])steel([x,y,h-10],tip(d),'knee');
 }
 add(lib.get('Build_PowerPoleMk1_C',['10013']),[x,y,h-7]);
 issue(kit,i?'North':'South',origin,[1,1,Math.ceil((h-origin[2])/4)],'C5 / cable mast. Connect both field ends separately.',{at,cables});
}
// Carry 120/min beneath C3. Keep the road between -56 and -40 clear.
const a=read('mine').belt.Output0;
const b=read('docks').find(r=>r.xyz.x===150750).sockets.Input0;
assert(!a.connected&&!b.connected&&Math.abs(a.yaw+90)<.01&&Math.abs(b.yaw+90)<.01);
const start=xyz(a),end=xyz(b),origin=[1504,-34,150];
const kit=conveyorKit(root,origin,start,-90,1983200000);
const {add,small,pads,steel,lift,poly,line,runs,checked,finish}=kit;
const X=start[0],Y=18,h=start[2],upper=178,turn=-106;
poly([[X,Y,h]]);
lift(upper,-90);
poly([[X,-18,upper]]);
poly([[X,-58,upper]]);
poly([[X,-88,upper]]);
poly([[X,turn,upper],[end[0],turn,upper]]);
lift(end[2],90);
poly([end]);
const {tip,length,maxGrade}=finish();
assert(K.len(K.sub(tip,end))<.001 && maxGrade<.001 && runs.length===8);
const ground=read('bearing').rack,extra=read('rack-extra');
const bearing=(row)=>{
 const [x,y,g]=row[0],z=Math.floor(Math.max(...row.map(q=>q[2]))*4+.5)/4-1.65;
 assert(row.length===5&&row.every(p=>p[4]&&p[2]>z-.01&&p[2]<z+2));
 const center=[x,y,z];
 add(small,center);pads.push({center,ground:g,small:true});return z+2;
};
for(const row of [ground[0],ground[4]]){
 const [x,y]=row[0],top=y===18?177:188,base=bearing(row);
 for(const s of [-1,1]){
  const u=x+s*1.65;
  // Upper lift receives from the west, leaving its west face open.
  if(y===18)steel([u,y,base],[u,y,top],'lift-frame');
  else steel([x,y+s*1.65,base],[x,y+s*1.65,top],'lift-frame');
  if(y===18)for(const z of [159,167,175]){
   steel([u,y,z],[u,y+2,z],'lift-tie');
   if(s===1)steel([x-1.65,y+2,z],[x+1.65,y+2,z],'lift-tie');
  }
 }
 if(y!==18)for(const z of [168,175,185])steel([x,y-1.65,z],[x,y+1.65,z],'lift-tie');
}
const deck=upper-1;
steel([end[0],turn-1.65,deck],[end[0],turn+1.65,deck],'traverse');
for(const row of [extra[0],extra[2],ground[2],ground[3]]){
 const [x,y]=row[0],base=bearing(row);
 steel([x,y,base],[x,y,deck],'column');
 steel([x,y,deck-4],[x,y+4,deck],'brace');
 if(y!==turn)steel([x,y,deck-4],[x,y-4,deck],'brace');
 steel([x-1.65,y,deck],[x+1.65,y,deck],'traverse');
}
for(const y of [Y,-6,-22]) {
 steel([X-1.65,y,deck],[X+1.65,y,deck],'traverse');
 if(y!==Y)for(const k of [-1,1])steel([X+1.65*k,y,deck],[X+1.65*k,y,187],'hanger');
}
for(const k of [-1,1])steel([X+k*.7,Y-1.5,deck],[X+k*.7,turn,deck],'stringer');
steel([X,turn,deck],[end[0],turn,deck],'stringer');
issue(kit,'Feed',origin,[3,20,10],'C5 · Copper ore 515. Connect dock before miner.',{start,end,length,maxGrade,line,runs,checked});
