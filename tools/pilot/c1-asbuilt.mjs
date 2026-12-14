// Read-only C1 field acceptance. Native costs, class counts, pivots, rotations,
// lengths and machine recipes are compared independently of the CAD export.
import {parseSave,cls,val,leaf,placedInstance} from '../planner/savelib.mjs';
import * as K from '../planner/bp-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const site='c1';
const root=fileURLToPath(new URL('../planner/runs/'+site+'/',import.meta.url));
const file=process.argv[2],world=parseSave(file);
assert.equal(world.header.sessionName,'test');
const read=n=>JSON.parse(fs.readFileSync(root+n+'.json'));
const lw=world.objs.find(o=>cls(o)==='FGLightweightBuildableSubsystem').specialProperties.buildables;
const rows=[];
const report={source:file.split('/').at(-1),saved:fs.statSync(file).mtime.toISOString(),stamps:[],machines:[]};
const norm=xyz=>['x','y','z'].map(q=>xyz[q]);

const source='production/F-'+site.toUpperCase()+'/';
const frame=read(source+'frame');
const builds=frame.tiles.map(t=>({...t,name:'HUB-'+t.name,key:t.name,path:source+'structure/'+t.name}));
for(const key of ['Core','Shell','Feed','Stair']){
 if(!fs.existsSync(root+'commission/placed-'+key+'.json'))continue;
 const issue=read('commission/'+key.toLowerCase());
 builds.push({...issue,key,path:issue.bp,runs:key==='Core'});
}
const progress=process.argv.includes('--progress');
for(const plan of builds){
 const {name,origin,cost}=plan;
 const pp=world.objs.filter(o=>cls(o)==='FGBlueprintProxy'&&val(o,'mBlueprintName')?.value===name);
 if(progress && !pp.length)continue;
 const paid=read('commission/placed-'+plan.key);
 assert.equal(pp.length,1,name);
 assert.deepEqual(paid.delta,cost);
 const anchor=plan.anchor??origin;
 assert.deepEqual(paid.xyz,anchor);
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
  assert([0,-90].includes(plan.yaw??0));
  // Native belts bake the stamp yaw into the spline, keeping identity actor rotation.
  const baked=/^Build_ConveyorBeltMk\d_C$/.test(kind)&&plan.yaw===-90;
  const q=plan.yaw===-90&&!baked?{x:s*(x+y),y:s*(y-x),z:s*(z-w),w:s*(w+z)}:{x,y,z,w};
  const pt=(plan.yaw===-90?[b,-a,c]:[a,b,c]).map((v,j)=>v+origin[j]*100);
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
  if((plan.runs || plan.key==='Feed') && /^Build_ConveyorBeltMk\d_C$/.test(kind)){
   const raw=val(o,'mSplineData'),want=piece.properties.mSplineData.values;
   assert.equal(raw.length,want.length);
   for(let j=0;j<want.length;j++)for(const field of ['Location','ArriveTangent','LeaveTangent']){
    const value=norm(raw[j].properties[field].value),local=norm(want[j].properties[field].value);
    const expected=baked?[local[1],-local[0],local[2]]:local;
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
 if(plan.runs){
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
  assert.equal(routes.length,13);
  for(const route of routes)for(const segment of route.beltsInChain)assert(belts.delete(segment.beltRef.pathName));
  assert.equal(belts.size,0);
  assert.equal(sockets,132);
  assert.equal(wires,6);
  report.connections={sockets,wires,routes:routes.length};
  console.log(report.connections);
 }
 report.stamps.push({name,counts,objects:issued.length,cost});
 console.log(name,issued.length,'matched');
}

if(report.stamps.some(t=>t.name==='HUB-C1-Feed')){
 const wires=world.objs.filter(o=>cls(o)==='Build_PowerLine_C');
 const grid=['2147390104','2146494890','2146494889','2146494888','2146494887','2146501902'];
 const from='Build_PowerPoleMk1_C_',mine='Build_MinerMk2_C_2146529526';
 const spans=grid.slice(1).map((id,i)=>[from+grid[i]+'.PowerConnection',from+id+'.PowerConnection']);
 spans.push([from+grid[0]+'.PowerConnection',mine+'.PowerInput']);
 report.feeders=spans.map(([a,b])=>{
  const match=wires.filter(o=>o.specialProperties.source.pathName.endsWith('.'+a)&&o.specialProperties.target.pathName.endsWith('.'+b));
  assert.equal(match.length,1,a+' -> '+b);return leaf(match[0].instanceName);
 });
 const first='Build_ConveyorBeltMk3_C_2146494934',last='Build_ConveyorBeltMk3_C_2146494931';
 const chain=world.objs.find(o=>cls(o).startsWith('FGConveyorChainActor')&&o.specialProperties.firstBelt.pathName.endsWith('.'+first))?.specialProperties;
 assert(chain&&chain.lastBelt.pathName.endsWith('.'+last)&&chain.beltsInChain.length===4&&Math.abs(chain.totalLength-9482.95)<1);
 for(const [a,b] of [[mine+'.Output0',first+'.ConveyorAny0'],[last+'.ConveyorAny1','Build_StorageContainerMk2_C_2146501865.Input0']]){
  for(const [key,peer] of [[a,b],[b,a]])assert(val(world.objs.find(o=>o.instanceName.endsWith('.'+key)),'mConnectedComponent')?.pathName.endsWith('.'+peer),key);
 }
 report.feed={segments:chain.beltsInChain.length,metres:chain.totalLength/100};
 console.log(report.feed,report.feeders.length,'field power spans');
}
if(!progress){
 assert.equal(report.stamps.length,builds.length);
 assert.equal(report.machines.length,builds.some(b=>b.runs)?4:0);
 const digest=p=>createHash('sha256').update(fs.readFileSync(p)).digest('hex');
 const verification={site:frame.id,source:report.source,saveHash:digest(file),frameHash:digest(root+source+'frame.json'),
   parts:frame.pads.length+frame.members.length,stamps:frame.tiles.map(t=>t.name),cost:frame.cost};
 assert.equal(report.stamps.slice(0,frame.tiles.length).reduce((a,b)=>a+b.objects,0),verification.parts);
 fs.writeFileSync(root+'commission/frames-verified.json',JSON.stringify(verification,null,2)+'\n');
 fs.writeFileSync(root+'commission/'+site+'-asbuilt.json',JSON.stringify(report,null,2)+'\n');
}
console.log('Verified',report.stamps.length,'stamps,',rows.length,'elements',report.saved);
