// Read-only C2 field acceptance. Native costs, class counts, pivots, rotations,
// lengths and machine recipes are compared independently of the CAD export.
import {parseSave,cls,val,leaf,placedInstance} from '../planner/savelib.mjs';
import * as K from '../planner/bp-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const east=process.argv.includes('--w1');
const cooling=process.argv.includes('--n3');
const site=cooling?'n3':east?'w1':process.argv.includes('--r2')?'r2':'c2';
const annex=site==='r2';
const root=fileURLToPath(new URL('../planner/runs/'+site+'/',import.meta.url));
const file=process.argv[2],world=parseSave(file);
assert.equal(world.header.sessionName,'test');
const read=n=>JSON.parse(fs.readFileSync(root+n+'.json'));
const lw=world.objs.find(o=>cls(o)==='FGLightweightBuildableSubsystem').specialProperties.buildables;
const rows=[];
const report={source:file.split('/').at(-1),saved:fs.statSync(file).mtime.toISOString(),stamps:[],machines:[]};
const norm=xyz=>['x','y','z'].map(q=>xyz[q]);

const source='production/F-'+site.toUpperCase()+'/';

const builds=[];
if(cooling){
 const hall=read('commission/works');
 builds.push({...hall,key:hall.name,path:hall.bp,runs:true,anchor:hall.origin,origin:hall.modelOrigin});
}
if(!cooling)for(const key of (east?['Grid','Frame','Hall','Feed']:annex?['Core','Bridge']:['Frame','Core','Stair'])){
 if(!fs.existsSync(root+'commission/placed-'+key+'.json'))continue;
 const issue=read('commission/'+key.toLowerCase());
 builds.push({...issue,key,path:issue.bp,runs:key==='Core'||key==='Hall'});
}
const progress=process.argv.includes('--progress');
for(const plan of builds){
 const {name,origin,cost}=plan;
 const pp=world.objs.filter(o=>cls(o)==='FGBlueprintProxy'&&val(o,'mBlueprintName')?.value===name);
 if(progress && !pp.length)continue;
 const paid=read('commission/placed-'+plan.key);
 assert.equal(pp.length,1,name);
 assert.deepEqual(cooling?paid.charged:paid.delta,cost);
 const anchor=plan.anchor??origin;
 assert.deepEqual(cooling?paid.pose.slice(0,3):[paid.x,paid.y,paid.z],anchor);
 if(cooling)assert.equal(leaf(pp[0].instanceName),paid.proxy);
 assert(Math.hypot(...norm(pp[0].transform.translation).map((n,j)=>n-100*anchor[j]))<1);
 const group=pp[0].instanceName;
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
  const kind=K.short(piece.typePath),{x,y,z,w}=piece.transform.rotation;
  const [a,b,c]=K.tr(piece),s=Math.SQRT1_2;
  assert([0,-90,90].includes(plan.yaw??0));
  // Native belts bake the stamp yaw into the spline, keeping identity actor rotation.
  const turn=(plan.yaw??0)/90;
  const baked=/^Build_ConveyorBeltMk\d_C$/.test(kind)&&turn!==0;
  const q=turn&&!baked?{x:s*(x-turn*y),y:s*(y+turn*x),z:s*(z+turn*w),w:s*(w-turn*z)}:{x,y,z,w};
  const rotate=([a,b,c])=>turn?[-turn*b,turn*a,c]:[a,b,c];
  const pt=rotate([a,b,c]).map((v,j)=>v+origin[j]*100);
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
  if((plan.runs || plan.key==='Feed') && (/^Build_ConveyorBeltMk\d_C$/.test(kind)||cooling&&kind==='Build_Pipeline_C')){
   const raw=val(o,'mSplineData'),want=piece.properties.mSplineData.values;
   assert.equal(raw.length,want.length);
   for(let j=0;j<want.length;j++)for(const field of ['Location','ArriveTangent','LeaveTangent']){
    const value=norm(raw[j].properties[field].value),local=norm(want[j].properties[field].value);
    const expected=baked?rotate(local):local;
    assert(Math.hypot(...value.map((n,i)=>n-expected[i]))<.2,'Belt spline mismatch at '+pt);
   }
  }
  if((plan.runs || plan.key==='Feed') && /^Build_ConveyorLiftMk\d_C$/.test(kind)){
   const got=val(o,'mTopTransform').properties,want=piece.properties.mTopTransform.value.properties;
   assert(Math.abs(got.Translation.value.z-want.Translation.value.z)<.1);
   const rotation=got.Rotation?.value??K.quatYaw(0); // Identity omitted in saves.
   assert(Math.abs(['x','y','z','w'].reduce((d,k)=>d+rotation[k]*want.Rotation.value[k],0))>.99999);
  }
  const rec=piece.properties?.mCurrentRecipe?.value?.pathName;
  if(rec){
   assert.equal(val(o,'mCurrentRecipe')?.pathName,rec);
   if(cooling)assert(Math.abs(val(o,'mPendingPotential')-piece.properties.mPendingPotential.value)<.00001);
   if(annex){
    assert.equal(leaf(rec),'Recipe_Computer_C');
    assert(Math.abs(val(o,'mPendingPotential')-.7)<.00001);
   }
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
 if(plan.runs||east&&['Grid','Feed'].includes(plan.key)){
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
  const chains=world.objs.filter(o=>cls(o).startsWith('FGConveyorChainActor')).map(o=>o.specialProperties);
  const belts=new Set(actors.filter(o=>/^Build_Conveyor(Belt|Lift)Mk/.test(cls(o))).map(o=>o.instanceName));
  const routes=chains.filter(c=>belts.has(c.firstBelt.pathName));
  const expected=cooling?[5,124,8]:east?{Grid:[0,0,2],Hall:[67,444,39],Feed:[1,12,0]}[plan.key]:annex?[12,118,7]:[19,134,9];
  assert.equal(routes.length,expected[0]);
  for(const route of routes)for(const segment of route.beltsInChain)assert(belts.delete(segment.beltRef.pathName));
  assert.equal(belts.size,0);
  assert.equal(sockets,expected[1]);
  assert.equal(wires,expected[2]);
  const details={sockets,wires,routes:routes.length};
  if(plan.runs)report.connections=details;
  else report[plan.key]=details;
  console.log(details);
  if(east&&plan.key==='Feed'&&!progress){
   const chain=routes[0];
   for(const [belt,socket,ref] of [[chain.firstBelt,'ConveyorAny0','Build_MinerMk2_C_2146166277.Output0'],
      [chain.lastBelt,'ConveyorAny1','Build_StorageContainerMk2_C_2146108172.Input0']]){
    const key=belt.pathName+'.'+socket;
    const peer=val(byId.get(key),'mConnectedComponent').pathName;
    assert(peer.endsWith('.'+ref));
    assert.equal(val(byId.get(peer),'mConnectedComponent').pathName,key);
   }
   assert(Math.abs(chain.totalLength/100-plan.length)<.1);
   details.metres=chain.totalLength/100;
   details.oreInTransit=chain.items.length;
  }
 }
 report.stamps.push({name,counts,objects:issued.length,cost});
 console.log(name,issued.length,'matched');
}


if(!progress){
 assert.equal(report.stamps.length,cooling?1:east?4:annex?2:3);
 assert.equal(report.machines.length,cooling?2:east?19:annex?2:6);
 assert.equal(rows.length,cooling?577:east?1046:annex?328:217);
 report.sha256=createHash('sha256').update(fs.readFileSync(file)).digest('hex');
 const spans=world.objs.filter(o=>cls(o)==='Build_PowerLine_C');
 if(east){
  report.grid={};
  for(const key of ['source','miner','hall']){
   const {src,dst}=read('commission/wire-'+key);
   const refs=spans.filter(o=>o.specialProperties.source.pathName.split('.').at(-2)===src&&
     o.specialProperties.target.pathName.split('.').at(-2)===dst);
   assert.equal(refs.length,1,key);
   report.grid[key]=leaf(refs[0].instanceName);
  }
 }else{
 const feed=read(cooling?'commission/hall-feeder':'commission/feeder');
 const extra=cooling?{source:feed.src,dest:feed.dst}:feed;
 const line=spans.filter(o=>o.specialProperties.source.pathName.endsWith('.'+extra.source+'.PowerConnection')&&
   o.specialProperties.target.pathName.endsWith('.'+extra.dest+'.PowerConnection'));
 assert.equal(line.length,1);
 report.grid=leaf(line[0].instanceName);
 }
 fs.writeFileSync(root+'commission/'+site+'-asbuilt.json',JSON.stringify(report,null,2)+'\n');
}
console.log('Verified',report.stamps.length,'stamps,',rows.length,'elements',report.saved);
