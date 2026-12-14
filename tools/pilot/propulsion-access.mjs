// Survey-controlled propulsion service deck and cooling hall approach.
// Real coordinates in metres. The east dock is for personnel and freight
// handling. The campaign's existing material dispatch remains separate.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,parseSave,cls,leaf,placedInstance} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
import fs from 'node:fs';
const root=fileURLToPath(new URL('../planner/runs/t1-propulsion/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(root+'commission/'+k+'.json'));
const {air}=read('east-pier-survey'),{feet,seats,stair}=read('pier-790'),shafts=read('pier-shafts');
assert.equal(air.length,80);
assert.equal(shafts.length,50);
assert.equal(seats.length,50);
assert.equal(feet.length,10);
assert(stair.length>=50);
assert([...air,...shafts,...stair].every(([,q])=>q.hit===false));
const file=process.argv[2],hash=()=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const source=hash(),world=parseSave(file);
const installed=process.argv.includes('--installed');
assert.equal(world.header.sessionName,'test');
const lite=world.objs.find(o=>cls(o)==='FGLightweightBuildableSubsystem').specialProperties.buildables;
const gates=lite.filter(t=>leaf(t.typeReference.pathName)==='Build_Wall_Concrete_Gate_8x4_C').flatMap(t=>t.instances.filter(placedInstance).map(i=>K.mul(K.tr(i),.01)));
for(const p of [[768,796,160],[768,730,160],[828,868,136]]){
 assert.equal(gates.filter(q=>K.len(K.sub(q,p))<.005).length,1,'Gate at '+p);
}
const costs={...loadGameData().gameData.buildings};
if(!costs.Build_CatwalkCorner_C?.buildCost?.length)costs.Build_CatwalkCorner_C=costs.Build_CatwalkStraight_C;
for(const [id,origin,dims,start,end]of [
 ['Dock',[776,762,120],[2,10,6],0,4],['Link',[804,838,112],[6,9,7],4,10]
]){
 const name='HUB-Propulsion-'+id;
 const proxies=world.objs.filter(o=>cls(o)==='FGBlueprintProxy'&&o.properties.mBlueprintName?.value?.value===name);
 assert.equal(proxies.length,installed?1:0,'Check existing installation');
 const {base,lib,objects,members,add,steel,small}=conveyorKit(root,origin,origin,0,1987800000+start*10000);
 const pads=[],path=[];
 const slab=lib.get('Build_Foundation_Concrete_8x1_C',['10412','11103']);
 const post=lib.get('Build_PillarMiddle_C',['10299']);
 const rail=lib.get('Build_Railing_01_C',['4047']);
 const guard=(x,y,yaw)=>add(rail,[x,y,160],K.quatYaw(yaw));
 if(id==='Dock'){
  for(let y=726;y<802;y+=8)for(const x of [772,780])add(slab,[x,y,159.5]);
  // Leave the two east gates open. Close the 18 m gap between buildings
  // without letting either end of a railing protrude into a doorway.
  for(let y=724;y<802;y+=4)guard(784,y,0);
  for(const x of [770,774,778,782]){
   guard(x,722,90);
   if(x!==782)guard(x,802,90);
  }
  for(const y of [724,776,780,784,788])guard(768,y,0);
  // Stop at the gate jamb. The T1 wall already covers Y 800–802.
  steel([768,790,160.95],[768,791.75,160.95],'end rail');
  steel([768,790.85,160],[768,790.85,160.95],'post');
  for(const x of [769,774,778,783])steel([x,722,158.75],[x,802,158.75],'slab beam');
 }else{
  let tip=[782,802,160];
  function walk(kind,x,y,z,yaw){
   const p=[x,y,z],dir=a=>[Math.round(Math.cos(a*Math.PI/180)),Math.round(Math.sin(a*Math.PI/180)),0];
   const a=K.add(p,K.mul(dir(yaw+180),2));
   const b=K.add(K.add(p,K.mul(dir(yaw+(kind==='Corner'?90:0)),2)),[0,0,kind==='Stairs'?4:0]);
   assert(K.len(K.sub(a,tip))<.001||K.len(K.sub(b,tip))<.001,'Connection at '+tip);
   const entry=tip;
   tip=K.len(K.sub(a,tip))<.001?b:a;
   path.push({kind,p,yaw,entry,exit:tip});
   add(lib.get('Build_Catwalk'+kind+'_C',['11103']),p,K.quatYaw(yaw));
  }
  for(const y of [804,808])walk('Straight',782,y,160,90);
  walk('Corner',782,812,160,180);
  walk('Straight',786,812,160,0);
  walk('Corner',790,812,160,0);
  for(let y=816;y<=864;y+=4){
   const stair=(y>=820&&y<=828)||(y>=840&&y<=848);
   const z=160-Math.min(12,Math.max(0,y+2-818))-Math.min(12,Math.max(0,y+2-838));
   walk(stair?'Stairs':'Straight',790,y,z,stair?-90:90);
  }
  walk('Corner',790,868,136,180);
  for(let x=794;x<=826;x+=4)walk('Straight',x,868,136,0);
  assert.deepEqual(tip,[828,868,136]);
  for(const d of [-1.45,1.45]){
   const line=[[782+d,802,159.45],[782+d,812-d,159.45],[790+d,812-d,159.45],
     [790+d,818,159.45],[790+d,830,147.45],[790+d,838,147.45],[790+d,850,135.45],
     [790+d,868-d,135.45],[828,868-d,135.45]];
   for(let i=1;i<line.length;i++)steel(line[i-1],line[i],'walk beam');
  }
 }
 for(let i=start;i<end;i++){
  const [x,y]=feet[i],probes=seats.slice(5*i,5*i+5);
  assert(probes.every(([a,b,,k,ok])=>ok&&Math.abs(a-x)<=2&&Math.abs(b-y)<=2&&['LandscapeStreamingProxy','Landscape','FGCliffActor'].includes(k)));
  const lo=Math.min(...probes.map(q=>q[2])),hi=Math.max(...probes.map(q=>q[2]));
  const level=i<4?158.25:i<=5?158.95:i===6?146.95:134.95;
  const crown=level-(i===5?3.1:.25);
  const n=Math.ceil((crown-lo+.15)/4),bottom=crown-n*4;
  assert(bottom>=origin[2]&&bottom<lo&&hi-lo<2.1);
  pads.push({x,y,lo,hi,bottom,crown});
  add(small,[x,y,bottom+2]);
  for(let j=1;j<n;j++)add(post,[x,y,bottom+2+4*j]);
  if(i===5)steel([x,y,crown],[x,y,level],'riser');
  const transverse=i<4?7.95:1.95;
  if(i<9)steel([i<4?768.8:x-transverse,y,level],[x+transverse,y,level],'crosshead');
  else steel([x,y-transverse,level],[x,y+transverse,level],'crosshead');
  if(i<4)for(const sign of [-1,1])steel([x+1.6*sign,y,level-5],[x+6.8*sign,y,level],'cantilever');
 }
 const bp=K.makeBlueprint(base,name,objects,dims,id==='Dock'?'Both propulsion gates. Keep the SE opening for the Link.':'Propulsion dock to N3 west gate. Two flights, one rest landing.');
 bp.header.itemCosts=stampCost(objects,costs,lib);
 K.fixStructSizes(objects,bp.header.saveVersion);
 const store=root+'production/access/';
 fs.mkdirSync(store,{recursive:true});
 if(!installed)assert(!fs.existsSync(root+'commission/'+id+'-sent.json'),'Preserve the issued design');
 const w=installed?{sbp:store+name+'.sbp',cfg:store+name+'.sbpcfg'}:K.writeBlueprint(bp,store,name);
 const copy=K.loadBlueprint(w.sbp,w.cfg);
 assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 assert.equal(copy.objects.length,objects.length);
 const roots=copy.objects.filter(o=>o.transform).map(o=>({kind:K.short(o.typePath),p:K.add(origin,K.mul(K.tr(o),.01)),r:o.transform.rotation,length:o.properties.mLength?.value}));
 for(const {p} of roots){
  const [dx,dy,dz]=K.sub(p,origin);
  assert(Math.abs(dx)<=dims[0]*4&&Math.abs(dy)<=dims[1]*4&&dz>=0&&dz<=dims[2]*8,'Bounds at '+p);
 }
 const cost=Object.fromEntries(copy.header.itemCosts.map(([k,v])=>[K.short(k.pathName),v]));
 const sha=createHash('sha256').update(fs.readFileSync(w.sbp)).update(fs.readFileSync(w.cfg)).digest('hex');
 assert.equal(hash(),source);
 const plan={name,source,origin,dims,pads,path,roots,members,cost,sha,status:'Review only. Check structural and preview clearances before installation.'};
 if(installed){
  const placement=read(id+'-placed'),intent=read(id+'-sent'),before=read('pier-'+id);
  assert.equal(sha,intent.sha);
  assert.equal(sha,before.sha);
  assert.deepEqual(roots,before.roots.map(v=>({...v,length:v.length})));
  assert.equal(placement.stamp,name);
  assert.equal(intent.name,name);
  assert.equal(placement.proxy,leaf(proxies[0].instanceName));
  assert.deepEqual(placement.pose,id==='Dock'?[776,762,120,0]:[803,837,112,0]);
  assert(K.len(K.sub(K.mul(K.tr(proxies[0]),.01),placement.pose.slice(0,3)))<.005);
  assert.equal(intent.yaw,0);
  assert.deepEqual([intent.x,intent.y,intent.z],placement.pose.slice(0,3).map(x=>100*x));
  assert(Number(world.header.saveDateTime)/1000>placement.at);
  assert.deepEqual(placement.charged,cost);
  assert.deepEqual(intent.cost,cost);
  for(const [k,n] of Object.entries(cost))assert.equal(intent.before[k]-(placement.after[k]||0),n);
  const placed=lite.flatMap(t=>t.instances.filter(o=>placedInstance(o)&&leaf(o.blueprintProxy?.pathName)===placement.proxy)
    .map(o=>({kind:leaf(t.typeReference.pathName),p:K.mul(K.tr(o),.01),r:o.transform.rotation,length:o.instanceSpecificData?.properties?.BeamLength?.value})));
  assert.equal(placed.length,roots.length);
  for(const {kind,p,r,length} of roots){
   const i=placed.findIndex(o=>o.kind===kind&&K.len(K.sub(o.p,p))<.005&&Math.abs(r.x*o.r.x+r.y*o.r.y+r.z*o.r.z+r.w*o.r.w)>.99999);
   assert(i>=0,kind+' at '+p);
   if(kind==='Build_Beam_C')assert(Math.abs(placed[i].length-length)<.1,'Check beam at '+p);
   placed.splice(i,1);
  }
  plan.status='Installed';
  plan.pose=placement.pose;
 }
 fs.writeFileSync(root+'commission/pier-'+id+(installed?'-verified':'')+'.json',JSON.stringify(plan,null,1)+'\n');
 console.log(name,roots.length,cost);
}
