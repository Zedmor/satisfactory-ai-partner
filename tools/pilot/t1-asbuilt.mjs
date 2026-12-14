// Read-only propulsion field acceptance. Pass --rockets for T2 or --cubes for C7 after the save. Native costs, class counts, pivots, rotations,
// lengths and machine recipes are compared independently of the CAD export.
import {parseSave,cls,val,leaf,placedInstance} from '../planner/savelib.mjs';
import * as K from '../planner/bp-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const cubes=process.argv.includes('--cubes');
const pasta=process.argv.includes('--accelerator');
const site=pasta?'c8-accelerator':cubes?'c7-cubes':'t1-propulsion';
const root=fileURLToPath(new URL('../planner/runs/'+site+'/',import.meta.url));
const file=process.argv[2],digest=()=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const hash=digest(),world=parseSave(file);
assert.equal(world.header.sessionName,'test');
const read=n=>JSON.parse(fs.readFileSync(root+n+'.json'));
const lw=world.objs.find(o=>cls(o)==='FGLightweightBuildableSubsystem').specialProperties.buildables;
const rows=[];
const report={source:file.split('/').at(-1),saved:fs.statSync(file).mtime.toISOString(),stamps:[],machines:[]};
const norm=xyz=>['x','y','z'].map(q=>xyz[q]);

const rocket=process.argv.includes('--rockets'), folder=rocket?'commission/t2/':'commission/';
assert(Number(rocket)+Number(cubes)+Number(pasta)<=1);
for(const section of (pasta?['Bents','Deck','Feed','Dispatch']:cubes?['Hall','West','East']:['works'])){
 const m=read(folder+section), r=read(folder+((rocket||cubes||pasta)?'placed-'+section:'placed'));
 const plan={...m,origin:m.modelOrigin,anchor:m.origin,path:m.bp,runs:pasta?['Feed','Dispatch'].includes(section):!cubes||section==='Hall'};
 const {name,origin,cost}=plan;
 const pp=world.objs.filter(o=>cls(o)==='FGBlueprintProxy'&&val(o,'mBlueprintName')?.value===name);

 const paid={xyz:norm(r.pose).map(v=>v/100),delta:r.charged};
 assert.equal(pp.length,1,name);
 assert.deepEqual(paid.delta,cost);
 const anchor=plan.anchor??origin;
 assert.deepEqual(paid.xyz,anchor);
 assert(Math.hypot(...norm(pp[0].transform.translation).map((n,j)=>n-100*anchor[j]))<1);
 const group=pp[0].instanceName;assert.equal(leaf(group),r.proxy);
 const bp=K.loadBlueprint(root+plan.path+'.sbp',root+plan.path+'.sbpcfg');
 assert.deepEqual(Object.fromEntries(bp.header.itemCosts.map(([r,n])=>[leaf(r.pathName),n])),cost);
 const actors=world.objs.filter(o=>val(o,'mBlueprintProxy')?.pathName===group);
 const actual=actors.map(o=>({kind:cls(o),o}));
 for(const t of lw)for(const i of t.instances||[]){
  if(placedInstance(i)&&i.blueprintProxy?.pathName===group)actual.push({kind:leaf(t.typeReference.pathName),o:i});
 }
 const issued=bp.objects.filter(o=>o.transform);
 assert.equal(actual.length,issued.length,name);
 const counts={},notes=[],bind=new Map();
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
  if(o.instanceName)bind.set(piece.instanceName,o.instanceName);
  if((plan.runs||plan.north) && /^Build_ConveyorBeltMk\d_C$/.test(kind)){
   const raw=val(o,'mSplineData'),want=piece.properties.mSplineData.values;
   assert.equal(raw.length,want.length);
   for(let j=0;j<want.length;j++)for(const field of ['Location','ArriveTangent','LeaveTangent']){
    const value=norm(raw[j].properties[field].value),expected=norm(want[j].properties[field].value);
    assert(Math.hypot(...value.map((n,i)=>n-expected[i]))<.2,'Belt spline mismatch at '+pt);
   }
  }
  if((plan.runs||plan.north) && /^Build_ConveyorLiftMk\d_C$/.test(kind)){
   const got=val(o,'mTopTransform').properties,want=piece.properties.mTopTransform.value.properties;
   assert(Math.abs(got.Translation.value.z-want.Translation.value.z)<.1);
   const rotation=got.Rotation?.value??K.quatYaw(0); // Identity omitted in saves.
   assert(Math.abs(['x','y','z','w'].reduce((d,k)=>d+rotation[k]*want.Rotation.value[k],0))>.99999);
  }
  let rec=piece.properties?.mCurrentRecipe?.value?.pathName;
  if(rec){
   assert(Math.abs(val(o,'mPendingPotential',1)-(cubes ? .25 : rocket ? .6 : .32))<.0001);
   assert.equal(val(o,'mCurrentRecipe')?.pathName,rec);
   assert(Math.abs(o.properties.mPendingPotential.value-piece.properties.mPendingPotential.value)<.0001);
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
 if(plan.runs || plan.north){
  const byId=new Map(world.objs.map(o=>[o.instanceName,o]));
  const mapped=path=>{
   const i=path.lastIndexOf('.'), entity=bind.get(path.slice(0,i));
   assert(entity,'Missing owner for '+path);
   return entity+path.slice(i);
  };
  let sockets=0,wires=0;
  for(const piece of bp.objects){
   const ref=piece.properties?.mConnectedComponent?.value?.pathName;
   if(ref){
    const key=mapped(piece.instanceName);
    assert.equal(val(byId.get(key),'mConnectedComponent')?.pathName,mapped(ref),key);
    sockets++;
   }
   if(K.short(piece.typePath)==='Build_PowerLine_C'){
    const saved=byId.get(bind.get(piece.instanceName));
    for(const side of ['source','target'])
     assert.equal(saved.specialProperties[side].pathName,mapped(piece.specialProperties[side].pathName));
    wires++;
   }
  }
  const chains=world.objs.filter(o=>cls(o).startsWith('FGConveyorChainActor')).map(o=>({id:leaf(o.instanceName),...o.specialProperties}));
  const belts=new Set(actors.filter(o=>/^Build_Conveyor(Belt|Lift)Mk/.test(cls(o))).map(o=>o.instanceName));
  const routes=chains.filter(c=>belts.has(c.firstBelt.pathName));

  assert.equal(routes.length,pasta?(section==="Feed"?2:1):cubes?3:5);
  report.conveyors??=[];
  report.conveyors.push(...routes.map(chain=>({
    id:chain.id,lengthM:chain.totalLength/100,
    cargo:chain.items.reduce((items,v)=>{
      const k=leaf(v.item.itemReference.pathName);
      items[k]=(items[k]||0)+1;
      return items;
    },{})
  })));
  for(const route of routes)for(const segment of route.beltsInChain)assert(belts.delete(segment.beltRef.pathName));
  assert.equal(belts.size,0);
  if(pasta){
   assert.equal(sockets,section==='Feed'?4:2);
   assert.equal(wires,0);
   report.stamps.push({name,counts,sockets,wires,cost});
   continue;
  }
  assert.equal(sockets,cubes?36:80);assert.equal(wires,cubes?5:10);
  const power=read(folder+'power');
  const feeder=world.objs.filter(o=>cls(o)==='Build_PowerLine_C'&&
   ['source','target'].map(k=>o.specialProperties[k].pathName.split('.').at(-2)).sort().join()===[power.src,power.dst].sort().join());
  assert.equal(feeder.length,1);
  report.stamps.push({name,counts,sockets,wires,feeder:leaf(feeder[0].instanceName),cost,extra:power.charged});
 } else report.stamps.push({name,counts,cost});
}
if(pasta){
 const acc=read(folder+'accelerator');
 const machine=world.objs.find(o=>leaf(o.instanceName)===acc.receipt.actor);
 assert.equal(cls(machine),'Build_HadronCollider_C');
 const rec=leaf(val(machine,'mCurrentRecipe').pathName);
 assert.equal(rec,'Recipe_SpaceElevatorPart_9_C');
 const at=norm(machine.transform.translation).map(n=>n/100);
 assert(Math.hypot(...K.sub(at,[1416,148,176]))<.01);
 report.machines.push({id:acc.receipt.actor,recipe:rec,at,cost:acc.charged,pending:val(machine,'mPendingPotential',1)});
 report.cables=['power','branch'].map(key=>{
  const j=read(folder+key);
  const match=world.objs.filter(o=>cls(o)==='Build_PowerLine_C'&&['source','target'].map(k=>o.specialProperties[k].pathName.split('.').at(-2)).sort().join()===[j.src,j.dst].sort().join());
  assert.equal(match.length,1);
  return {id:leaf(match[0].instanceName),cost:j.charged};
 });
 assert.equal(rows.length,266);
 const byId=new Map(world.objs.map(o=>[o.instanceName,o]));
 report.connections=[];
 for(const [id,port]of [['2146890237','Input0'],['2146890236','Input1'],['2146892723','Output0']]){
  const end=machine.instanceName+'.'+port,peer=val(byId.get(end),'mConnectedComponent')?.pathName;
  assert(peer?.endsWith('Build_ConveyorBeltMk1_C_'+id+'.ConveyorAny'+(port==='Output0'?0:1)),end);
  assert.equal(val(byId.get(peer),'mConnectedComponent').pathName,end);
  report.connections.push([end,peer]);
 }
 for(const [belt,box]of [['2146890239','2147230557'],['2146890236','2146979558']]){
  const end=world.objs.find(o=>o.instanceName.endsWith('Build_ConveyorBeltMk1_C_'+belt+'.ConveyorAny0'));
  const peer=val(end,'mConnectedComponent')?.pathName;
  if(peer){
   assert(peer.endsWith('Build_StorageContainerMk2_C_'+box+'.Output1'));
   assert.equal(val(byId.get(peer),'mConnectedComponent').pathName,end.instanceName);
   report.connections.push([end.instanceName,peer]);
  }
 }
}
if(cubes){
 const combined={};
 for(const stamp of report.stamps)
  for(const [k,n] of Object.entries(stamp.cost))combined[k]=(combined[k]||0)+n;
 const kit=read(folder+'works');
 assert.deepEqual(combined,kit.cost);
 assert.equal(rows.length,kit.entities);
}
assert.equal(digest(),hash);report.hash=hash;
console.log(report.source,report.machines,rows.length,report.stamps.reduce((a,v)=>a+(v.sockets||0),0),report.stamps.reduce((a,v)=>a+(v.wires||0),0),report.connections?.length||0);
fs.writeFileSync(root+folder+'asbuilt.json',JSON.stringify(report,null,1)+'\n');
