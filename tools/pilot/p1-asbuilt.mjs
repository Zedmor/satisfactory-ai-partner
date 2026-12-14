// Read-only P1 field acceptance. Native costs, class counts, pivots, rotations,
// lengths and machine recipes are compared independently of the CAD export.
import {parseSave,cls,val,leaf,placedInstance} from '../planner/savelib.mjs';
import * as K from '../planner/bp-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/l2-live/',import.meta.url));
const file=process.argv[2],world=parseSave(file);
assert.equal(world.header.sessionName,'test');
const read=n=>JSON.parse(fs.readFileSync(root+n+'.json'));
const lw=world.objs.find(o=>cls(o)==='FGLightweightBuildableSubsystem').specialProperties.buildables;
const rows=[];
const report={source:file.split('/').at(-1),saved:fs.statSync(file).mtime.toISOString(),stamps:[],machines:[]};
const norm=xyz=>['x','y','z'].map(q=>xyz[q]);
const bx=read('bx'),coal=read('coal'),intake=read('coal-intake');
const main=read('main'),service=read('service'),tee=read('tee'),quartz=read('quartz');
const freight=['hm-return','p1-send','p1-copper-feed'];
if(fs.existsSync(root+'cu-line-joints.json'))freight.push('cu-line');
for(const plan of [read('landing'),read('frame'),{name:'HUB-P1-Works',...read('issued')['HUB-P1-Works']},read('feeder'),read('lake'),main,bx,coal,intake,service,tee,quartz,...freight.map(read)]){
 const {name,origin,cost}=plan;
 const pp=world.objs.filter(o=>cls(o)==='FGBlueprintProxy'&&val(o,'mBlueprintName')?.value===name);
 assert.equal(pp.length,1,name);
 const group=pp[0].instanceName;
 const bp=K.loadBlueprint(root+name+'.sbp',root+name+'.sbpcfg');
 assert.deepEqual(Object.fromEntries(bp.header.itemCosts.map(([r,n])=>[leaf(r.pathName),n])),cost);
 const actors=world.objs.filter(o=>val(o,'mBlueprintProxy')?.pathName===group);
 const actual=actors.map(o=>({kind:cls(o),o}));
 for(const t of lw)for(const i of t.instances||[]){
  if(placedInstance(i)&&i.blueprintProxy?.pathName===group)actual.push({kind:leaf(t.typeReference.pathName),o:i});
 }
 const issued=bp.objects.filter(o=>o.transform);
 if(plan===main){
  // Replace one corner, keeping the original paid water blueprint intact.
  const i=issued.findIndex(o=>K.short(o.typePath)==='Build_CatwalkCorner_C'&&
    K.tr(o).every((n,j)=>Math.abs(n+(origin[j]-tee.origin[j])*100)<.1));
  assert(i>=0);
  issued.splice(i,1);
  report.landingRevision={at:tee.origin,refund:tee.cost,replacement:tee.name};
 }
 assert.equal(actual.length,issued.length,name);
 const counts={},notes=[];
 for(const piece of issued){
  const kind=K.short(piece.typePath),q=piece.transform.rotation;
  const pt=K.tr(piece).map((v,j)=>v+origin[j]*100);
  let error=Infinity,idx=-1;
  for(const [i,m] of actual.entries()){
   if(!m||m.kind!==kind)continue;
   const r=m.o.transform.rotation;
   const a=Math.abs(['x','y','z','w'].reduce((s,k)=>s+r[k]*q[k],0));
   if(a<.99999)continue;
   const d=Math.hypot(...norm(m.o.transform.translation).map((v,j)=>v-pt[j]));
   if(d<error){idx=i;error=d}
  }
  if(idx<0||error>2){notes.push([kind,pt,Math.round(error)]);continue}
  const {o}=actual[idx];actual[idx]=null;
  if(plan.runs && /^Build_ConveyorBeltMk\d_C$/.test(kind)){
   const raw=val(o,'mSplineData'),want=piece.properties.mSplineData.values;
   assert.equal(raw.length,want.length);
   for(let j=0;j<want.length;j++)for(const field of ['Location','ArriveTangent','LeaveTangent']){
    const value=norm(raw[j].properties[field].value),expected=norm(want[j].properties[field].value);
    assert(Math.hypot(...value.map((n,i)=>n-expected[i]))<.2,'Belt spline mismatch at '+pt);
   }
  }
  if(plan.runs && /^Build_ConveyorLiftMk\d_C$/.test(kind)){
   const got=val(o,'mTopTransform').properties,want=piece.properties.mTopTransform.value.properties;
   assert(Math.abs(got.Translation.value.z-want.Translation.value.z)<.1);
   const rotation=got.Rotation?.value??K.quatYaw(0); // Identity omitted in saves.
   assert(Math.abs(['x','y','z','w'].reduce((d,k)=>d+rotation[k]*want.Rotation.value[k],0))>.99999);
  }
  const rec=piece.properties?.mCurrentRecipe?.value?.pathName;
  if(rec){
   assert.equal(val(o,'mCurrentRecipe')?.pathName,rec);
   report.machines.push({id:leaf(o.instanceName),recipe:leaf(rec),at:pt.map(v=>v/100)});
  }
  if(kind==='Build_Beam_C'){
   const len=o.instanceSpecificData?.properties?.BeamLength?.value;
   assert(Math.abs(len-piece.properties.mLength.value)<1,kind+' length at '+pt);
  }
  counts[kind]=(counts[kind]||0)+1;
  rows.push({name,kind,at:pt.map(v=>v/100)});
 }
 if(notes.length)console.log('unmatched',name,notes.length,notes.slice(0,5));
 assert.equal(notes.length,0,name);
 report.stamps.push({name,counts,objects:issued.length,cost});
 console.log(name,issued.length,'matched');
}
assert.equal(report.machines.length,9);
const shop=read('service-shop');
const bench=world.objs.find(o=>leaf(o.instanceName)===shop.actor.name);
assert(bench && cls(bench)==='Build_Workshop_C');
assert(Math.hypot(...norm(bench.transform.translation).map((v,i)=>v-norm(shop.actor.xyz)[i]))<1);
report.workshop={actor:shop.actor.name,at:norm(bench.transform.translation).map(n=>n/100),cost:shop.cost};
// The blueprint only contains three internal wires. Prove both field
// connections and each machine's path to the station in the actual save.
const graph=new Map();
for(const w of world.objs.filter(o=>cls(o)==='Build_PowerLine_C')){
 const owner=ref=>ref?.pathName?.split('.').at(-2);
 const a=owner(w.specialProperties?.source),b=owner(w.specialProperties?.target);
 if(!a||!b)continue;
 for(const [u,v] of [[a,b],[b,a]]){
  if(!graph.has(u))graph.set(u,new Set());
  graph.get(u).add(v);
 }
}
const route=['Build_TrainStation_C_2147179690',...[3501,3500,3499,3498].map(n=>'Build_PowerPoleMk1_C_214729'+n),'Build_PowerPoleMk1_C_2147319973'];
for(let i=1;i<route.length;i++)assert(graph.get(route[i-1])?.has(route[i]),'Missing saved span to '+route[i]);
const live=new Set([route[0]]);
for(const u of live)for(const v of graph.get(u)||[])live.add(v);
for(const m of report.machines)assert(live.has(m.id),'No power path to '+m.id);
report.feeder={route,connected:report.machines.length};
console.log('Verified 5 supply spans and 9 paths to the P1 station');
const water=read('wx101'), pumpIDs=['Build_PipelinePump_C_2147262052','Build_PipelinePump_C_2147262051'];
for(const id of [water.actor.name,...pumpIDs])assert(live.has(id),'Water utility disconnected '+id);
const obs=world.objs.find(o=>leaf(o.instanceName)===water.actor.name);
assert(obs&&Math.hypot(...norm(obs.transform.translation).map((v,i)=>v-norm(water.actor.xyz)[i]))<1);
const joints=new Map();
for(const o of world.objs){
 const t=val(o,'mConnectedComponent')?.pathName;
 if(t)joints.set(o.instanceName,t);
}
const components=new Map(world.objs.map(o=>[o.instanceName,o]));
const actorsById=new Map(world.objs.filter(o=>o.transform).map(o=>[leaf(o.instanceName),o]));
function trace(source,target,ids){
 const path=[source.actor,...ids,target.actor];
 for(let i=0;i<path.length-1;i++){
  const k=i===0?source.port:path[i].includes('AttachmentMerger')?'Output1':'ConveyorAny1';
  const out=actorsById.get(path[i]).instanceName+'.'+k;
  const into=joints.get(out);
  assert(into && joints.get(into)===out,'Open dispatch joint '+out);
  assert.equal(into.slice(0,into.lastIndexOf('.')),actorsById.get(path[i+1]).instanceName);
  if(i===path.length-2)assert.equal(leaf(into),target.port);
 }
 return path;
}
report.freight={};
// Sample the saved Hermite splines in world metres. Never draw a segment
// between adjacent entries of the manifest (the two feeders are separate).
function worldLine(o) {
 const start=norm(o.transform.translation),rotation=o.transform.rotation;
 const world=p=>K.mul(K.add(start,K.qrot(rotation,p)),.01);
 if(cls(o).includes('Lift'))return [world([0,0,0]),world(norm(val(o,'mTopTransform').properties.Translation.value))];
 const knots=val(o,'mSplineData').map(v=>v.properties),out=[];
 for(let j=1;j<knots.length;j++){
  const a=knots[j-1],b=knots[j],p=norm(a.Location.value),q=norm(b.Location.value);
  const u=norm(a.LeaveTangent.value),v=norm(b.ArriveTangent.value);
  const count=/Railroad/.test(cls(o))?24:8;
  for(let i=j===1?0:1;i<=count;i++){
   const t=i/count,t2=t*t,t3=t*t2;
   out.push(world(p.map((n,k)=>n*(2*t3-3*t2+1)+q[k]*(3*t2-2*t3)+u[k]*(t3-2*t2+t)+v[k]*(t3-t2))));
  }
 }
 return out;
}
const transfer={routes:[],tracks:[],stations:[]};
for(const key of freight){
 const a=read(key),ids=read(key+'-actors');
 assert.equal(ids.length,a.runs.length+Number(!!a.merger));
 const suffix=a.merger?[ids.at(-1),...ids.slice(2,-1)]:[];
 const paths=[trace(a.src,a.dst,a.merger?[ids[0],...suffix]:ids)];
 if(a.merger)paths.push(trace(a.other,a.dst,[ids[1],...suffix]));
 report.freight[key]={name:a.name,metres:a.length,paths};
 const lines=a.runs.map((r,i)=>{
  const pts=worldLine(actorsById.get(ids[i]));
  for(const [p,q] of [[pts[0],r.from],[pts.at(-1),r.to]])assert(K.len(K.sub(p,q))<.02,'End mismatch '+ids[i]);
  return {id:ids[i],kind:r.lift?'lifts':'belts',pts};
 });
 transfer.routes.push({key,name:a.name,cost:a.cost,metres:a.length,members:a.members,pads:a.pads,merger:a.merger,lines});
 console.log('Verified',key,paths.length,'freight paths');
}
const railProxy=world.objs.find(o=>cls(o)==='FGBlueprintProxy'&&val(o,'mBlueprintName')?.value==='HUB-L2-South').instanceName;
const railObjects=world.objs.filter(o=>val(o,'mBlueprintProxy')?.pathName===railProxy);
const track=railObjects.filter(o=>cls(o)==='Build_RailroadTrack_C');
for(const alignment of read('alignment').tracks){
 const pts=[];
 for(const [a,b] of alignment){
  const i=track.findIndex(o=>K.len(K.sub(norm(o.transform.translation),K.mul(a,100)))<1);
  assert(i>=0,'Track missing near '+a);
  const section=worldLine(track.splice(i,1)[0]);
  assert(K.len(K.sub(section.at(-1),b))<.015);
  pts.push(...section.slice(pts.length?1:0));
 }
 transfer.tracks.push(pts);
}
assert(!track.length);
for(const o of railObjects.filter(o=>/^Build_(TrainStation|TrainDockingStation)_C$/.test(cls(o)))){
 transfer.stations.push({id:leaf(o.instanceName),at:K.mul(norm(o.transform.translation),.01),yaw:K.yawOf(o.transform.rotation)});
}
assert.equal(transfer.stations.length,6);
// Follow each actual output instead of inferring throughput from the stamp.
const routeBX=[];
let head=world.objs.find(o=>leaf(o.instanceName)==='Build_MinerMk2_C_2146704209').instanceName;
const expected=['MinerMk2',...Array(3).fill('ConveyorBeltMk3'),'StorageContainerMk1',
 ...Array(bx.runs.length).fill('ConveyorBeltMk3'),'ConveyorAttachmentMerger'];
for (let i=0;i<40;i++){
 const part=components.get(head),kind=cls(part);
 if(i<expected.length)assert.equal(kind,'Build_'+expected[i]+'_C');
 assert(!routeBX.includes(leaf(head)));
 routeBX.push(leaf(head));
 if(kind==='Build_OilRefinery_C')break;
 const outlet=kind==='Build_MinerMk2_C'?'Output0':/Belt|Lift/.test(kind)?'ConveyorAny1':'Output1';
 const out=head+'.'+outlet,into=joints.get(out);
 assert(into&&joints.get(into)===out,'BX open output '+out);
 head=into.slice(0,into.lastIndexOf('.'));
}
assert.equal(routeBX.at(-1),'Build_OilRefinery_C_2147319993');
assert.equal(routeBX[4],'Build_StorageContainerMk1_C_2146664937');
assert.equal(routeBX[expected.length],'Build_ConveyorBeltMk2_C_2147319987');
report.bauxite={path:routeBX,metres:bx.length};
console.log('Verified BX conveying path',routeBX.length,'actors to refinery');
const mine=read('coal-miner').actor,ca=read('coal-actors'),feed=read('coal-intake-actors');
const supply=[route[1],...ca.posts.map(p=>p[0].name),mine.name];
for(let i=1;i<supply.length;i++)assert(graph.get(supply[i-1])?.has(supply[i]),'Open coal span '+supply[i]);
assert(live.has(mine.name));
const miner=world.objs.find(o=>leaf(o.instanceName)===mine.name);
assert(Math.hypot(...norm(miner.transform.translation).map((v,i)=>v-norm(mine.xyz)[i]))<1);
const co=[];
head=miner.instanceName;
for(let i=0;i<40;i++){
 const kind=cls(components.get(head));
 assert(!co.includes(leaf(head)));
 co.push(leaf(head));
 if(kind==='Build_OilRefinery_C')break;
 const port=i===0?'Output0':i===2?'Output1':'ConveyorAny1';
 const out=head+'.'+port,into=joints.get(out);
 assert(into&&joints.get(into)===out,'Coal open output '+out);
 head=into.slice(0,into.lastIndexOf('.'));
}
console.log('Coal path',co.length,co.slice(-5));
assert.deepEqual(co.slice(0,4),[mine.name,feed.belt,feed.merger,ca.mine[0].name]);
assert.deepEqual(co.slice(coal.runs.length+2,coal.runs.length+5),
 [ca.works[0].name,read('coal-west').outlet.peer,'Build_ConveyorBeltMk1_C_2147319986']);
assert.equal(co.at(-1),'Build_OilRefinery_C_2147319992');
const payment=read('revisions/coal-A/coal').cost;
assert.deepEqual({...payment,Desc_Cement_C:payment.Desc_Cement_C-5},coal.cost);
report.coal={path:co,supply,metres:coal.length+intake.length+K.len(K.sub(coal.tip,coal.end))};
const qm=read('quartz-miner').actor,qa=read('quartz-actors');
const qs=[read('quartz-grid').src,...qa.posts,qm.name];
assert.equal(qs.length,16);
for(let i=1;i<qs.length;i++)assert(graph.get(qs[i-1])?.has(qs[i]),'Open quartz span '+qs[i]);
assert(live.has(qm.name));
const qmine=world.objs.find(o=>leaf(o.instanceName)===qm.name);
assert.equal(cls(qmine),'Build_MinerMk2_C');
assert(Math.hypot(...norm(qmine.transform.translation).map((v,i)=>v-norm(qm.xyz)[i]))<1);
const queue=[qmine.instanceName],seen=new Set(),branches={},targets=[];
for(const u of queue){
 const id=leaf(u),kind=cls(components.get(u));
 assert(!seen.has(id),'Loop on quartz conveyor '+id);
 seen.add(id);
 if(kind==='Build_ConstructorMk1_C'){targets.push(id);continue}
 const edges=Array.from(joints).filter(([a])=>a.startsWith(u+'.')&&/\.(Output\d|ConveyorAny1)$/.test(a));
 assert.equal(edges.length,kind==='Build_ConveyorAttachmentSplitter_C'?2:1,'Quartz outlets '+id);
 branches[id]=edges.map(([a,b])=>{
  assert.equal(joints.get(b),a,'Quartz open connection '+a);
  const next=b.slice(0,b.lastIndexOf('.'));
  queue.push(next);
  return leaf(next);
 });
}
assert.deepEqual(targets.sort(),[82,83,84].map(n=>'Build_ConstructorMk1_C_21473198'+n));
const qp=Array.from(seen);
assert.equal(qp[1],qa.belt);
assert.equal(qp.filter(id=>id.startsWith('Build_ConveyorBeltMk3_C_')).length,25);
assert.deepEqual(qp.slice(26,28),[qa.merger,'Build_ConveyorBeltMk1_C_2147319985']);
report.quartz={path:qp.slice(0,28),branches,targets,supply:qs,metres:quartz.length};
console.log('Verified 15 quartz spans, 25 Mk.3 sections, two splits and all three constructors');
// The byproduct and the three constructors must each feed BOTH foundries.
const exits=new Map();
for(const [a,b] of joints){
 if(!/\.(Output\d|ConveyorAny1)$/.test(a))continue;
 const u=a.slice(0,a.lastIndexOf('.'));
 if(!exits.has(u))exits.set(u,[]);
 exits.get(u).push([a,b]);
}
const silica={};
for(const src of [...targets,routeBX.at(-1)]){
 const pending=[world.objs.find(o=>leaf(o.instanceName)===src).instanceName],found=[];
 for(const u of pending){
  const k=cls(components.get(u));
  if(k==='Build_FoundryMk1_C'){found.push(leaf(u));continue}
  const ports=exits.get(u)||[];
  assert.equal(ports.length,k==='Build_ConveyorAttachmentSplitter_C'?2:1,'Silica exit '+u);
  for(const [a,b] of ports){
   assert.equal(joints.get(b),a);
   const v=b.slice(0,b.lastIndexOf('.'));
   assert(!pending.includes(v) && pending.length<40);
   pending.push(v);
  }
 }
 assert.deepEqual(found.sort(),[52,53].map(n=>'Build_FoundryMk1_C_21473197'+n));
 silica[src]=pending.map(leaf);
}
report.silica=silica;
console.log('Verified feed from all four silica sources to both foundries');
// Trace both product destinations for the HM-1 dispatch display. A source
// buffer can fill while the train is parked and the Hamburg bay stays empty.
report.dispatch={};
for(const [key,producer,bin,bay] of [
 ['casings','Build_ConstructorMk1_C_2147319751','Build_StorageContainerMk2_C_2147319493','1A01'],
 ['sheets','Build_AssemblerMk1_C_2147319596','Build_StorageContainerMk2_C_2147319594','1A03']
]){
 const path=[producer];
 let current=world.objs.find(o=>leaf(o.instanceName)===producer).instanceName;
 while(leaf(current)!==bin){
  const ports=path.length===1?['Output0','Output1']:['ConveyorAny1'];
  const edges=ports.map(port=>current+'.'+port).filter(k=>joints.has(k));
  assert.equal(edges.length,1,'Dispatch port '+current);
  const next=joints.get(edges[0]);
  assert.equal(joints.get(next),edges[0]);
  current=next.slice(0,next.lastIndexOf('.'));
  assert(!path.includes(leaf(current)) && path.length<32);
  assert(leaf(current)===bin || /^Build_Conveyor(Belt|Lift)Mk1_C_/.test(leaf(current)));
  path.push(leaf(current));
 }
 report.dispatch[key]={path,bay,at:norm(components.get(current).transform.translation).map(n=>n/100)};
 console.log(key,path.length,'connected actors to',bin);
}
const cells=[],lift=[];
let port=obs.instanceName+'.FGPipeConnectionFactory';
for(let i=0;i<24;i++){
 const to=joints.get(port);
 if(!to)break;
 assert.equal(joints.get(to),port,'Missing reciprocal connection');
 const part=to.slice(0,to.lastIndexOf('.')),thing=components.get(part);
 if(cls(thing)==='Build_PipelinePump_C'){
  assert(to.endsWith('.Connection0'));
  lift.push(leaf(part)); port=part+'.Connection1';
 }else if(cls(thing)==='Build_Pipeline_C'){
  cells.push({id:leaf(part),m3:val(thing,'mFluidBox')?.value??0});
  port=part+(to.endsWith('.PipelineConnection0')?'.PipelineConnection1':'.PipelineConnection0');
 }else break;
}
assert.deepEqual(lift,pumpIDs);
const incoming=['2147256912','2147262050','2147262049','2147262048','2147262047','2147262046','2147262045','2147243568','2147319978'].map(n=>'Build_Pipeline_C_'+n);
assert.deepEqual(cells.map(o=>o.id),incoming,'Expected both field connections and the hall inlet');
const junction=joints.get(port)?.split('.').at(-2);
assert.equal(junction,'Build_PipelineJunction_Cross_C_2147319979');
const passage=[junction,'Build_Pipeline_C_2147319975','Build_OilRefinery_C_2147319993'];
for(let i=1;i<passage.length;i++){
 const edge=Array.from(joints).find(([a,b])=>a.split('.').at(-2)===passage[i-1] && b.split('.').at(-2)===passage[i]);
 assert(edge && joints.get(edge[1])===edge[0],'No pipe to '+passage[i]);
}
report.water={intake:water.actor.name,lift,cells,passage};
console.log('Both field joints and reciprocal connections to the alumina refinery verified');
console.log('Intake and 2 pumps powered. Saved water in m3',cells.map(q=>q.m3.toFixed(1)));
report.matched=rows.length;
fs.writeFileSync(root+'p1-installed.json',JSON.stringify(report,null,1));
fs.writeFileSync(root+'l2-freight.json',JSON.stringify(transfer,(_,v)=>typeof v==='number'?Math.round(v*1000)/1000:v));
console.log('Total',rows.length,'recipes',report.machines.length);
