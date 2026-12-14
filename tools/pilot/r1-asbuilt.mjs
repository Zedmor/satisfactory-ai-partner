// Read-only R1 field acceptance. Native costs, class counts, pivots, rotations,
// lengths and machine recipes are compared independently of the CAD export.
import {parseSave,cls,val,leaf,placedInstance} from '../planner/savelib.mjs';
import * as K from '../planner/bp-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const site=process.argv.includes('--e1')?'e1':'r1';
const fitted=site==='e1' && process.argv.includes('--fitted');
const recipes=JSON.parse(fs.readFileSync(fileURLToPath(new URL('../planner/recipe-paths.json',import.meta.url))));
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
if(fs.existsSync(root+'commission/placed-Works.json')){
 const issue=read(site==='e1'?'commission/startup':'commission/lit');
 builds.push({...issue,key:'Works',path:issue.bp,runs:true});
}
if(fs.existsSync(root+'commission/placed-Stair.json')){
 const stair=read('commission/stair');
 builds.push({...stair,key:'Stair',path:stair.bp});
}
if(site==='e1'&&fs.existsSync(root+'commission/placed-North.json')){
 const dock=read('commission/dock');
 builds.push({...dock,key:'North',path:dock.bp,north:true});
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
  if(fitted && kind==='Build_AssemblerMk1_C'){
   const [key,clock]=({
    '2146587643':['Recipe_ElectromagneticControlRod_C',0.125],
    '2146587642':['Recipe_SpaceElevatorPart_6_C',0.5],
    '2146587530':['Recipe_SpaceElevatorPart_7_C',0.6667]
   })[o.instanceName.slice(-10)];
   assert(rec===undefined || rec===recipes[key]);
   rec=recipes[key];assert(rec);
   for(const prop of ['mCurrentPotential','mPendingPotential'])
    assert(Math.abs(val(o,prop)-clock)<0.00001,key+' '+prop);
  }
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
  const chains=world.objs.filter(o=>cls(o).startsWith('FGConveyorChainActor')).map(o=>o.specialProperties);
  const belts=new Set(actors.filter(o=>/^Build_Conveyor(Belt|Lift)Mk/.test(cls(o))).map(o=>o.instanceName));
  const routes=chains.filter(c=>belts.has(c.firstBelt.pathName));
  assert.equal(routes.length,plan.north?1:8);
  for(const route of routes)for(const segment of route.beltsInChain)assert(belts.delete(segment.beltRef.pathName));
  assert.equal(belts.size,0);
  if(plan.north){
   assert.equal(sockets,6);
   assert.equal(wires,0);
   const route=routes[0],first=route.firstBelt.pathName,last=route.lastBelt.pathName;
   assert(Math.abs(route.totalLength-plan.length*100)<1);
   assert.equal(route.beltsInChain.length,3);
   const elevator=world.objs.find(o=>o.instanceName.endsWith('.Build_SpaceElevator_C_2147315430'));
   const check=(a,b)=>assert.equal(val(byId.get(a),'mConnectedComponent')?.pathName,b);
   check(elevator.instanceName+'.Input5',last+'.ConveyorAny1');
   check(last+'.ConveyorAny1',elevator.instanceName+'.Input5');
   for(const [port,id]of [['Input4','Build_ConveyorLiftMk1_C_2147192959'],['Input6','Build_ConveyorBeltMk1_C_2147192434']])
     assert(val(byId.get(elevator.instanceName+'.'+port),'mConnectedComponent').pathName.endsWith('.'+id+'.ConveyorAny1'));
   const bin=actors.find(o=>cls(o)==='Build_StorageContainerMk1_C');
   check(bin.instanceName+'.Output1',first+'.ConveyorAny0');
   report.north={sockets,metres:route.totalLength/100,container:leaf(bin.instanceName),input:5};
   console.log(report.north);
  }else{
  const pole=site==='e1'?'2146587618':'2146645512';
  const tie=world.objs.filter(o=>cls(o)==='Build_PowerLine_C' &&
    o.specialProperties.source.pathName.endsWith('Build_PowerPoleMk1_C_2146747136.PowerConnection') &&
    o.specialProperties.target.pathName.endsWith('Build_PowerPoleMk1_C_'+pole+'.PowerConnection'));
  assert.equal(tie.length,1);
  assert.equal(sockets,site==='e1'?140:172);
  assert.equal(wires,site==='e1'?11:21);
  report.connections={sockets,wires,feeder:leaf(tie[0].instanceName),routes:routes.length};
  if(site==='e1'){
   const machine='Build_AssemblerMk1_C_2146587530';
   const rod='Build_AssemblerMk1_C_2146587643',mag='Build_AssemblerMk1_C_2146587642';
   const bin='Build_StorageContainerMk2_C_214658';
   report.freight={};
   for(const [tag,from,to,code,length] of [
    ...(fitted ? [
     ['ST-101',bin+'7529.Output1',rod+'.Input1','CircuitBoardHighSpeed',9642.61],
     ['ST-103',bin+'7527.Output1',rod+'.Input0','Stator',12067.54],
     ['AS-101',rod+'.Output0',mag+'.Input1','ElectromagneticControlRod',5988.99],
     ['ST-105',bin+'7387.Output1',mag+'.Input0','SpaceElevatorPart_2',13056.81],
     ['ST-107',mag+'.Output0',bin+'7385.Input0','SpaceElevatorPart_6',13656.81]
    ] : []),
    ['ST-102',bin+'7528.Output1',machine+'.Input0','SpaceElevatorPart_5',10403.33],
    ['ST-104',bin+'7388.Output1',machine+'.Input1','ComputerSuper',12710.58],
    ['ST-106',machine+'.Output0',bin+'7386.Input0','SpaceElevatorPart_7',13017.54]
   ]){
    const peer=path=>val(byId.get(path),'mConnectedComponent')?.pathName;
    const lines=routes.filter(r=>peer(r.firstBelt.pathName+'.ConveyorAny0')?.endsWith('.'+from));
    assert.equal(lines.length,1,tag);
    const [r]=lines;
    assert(peer(r.lastBelt.pathName+'.ConveyorAny1')?.endsWith('.'+to),tag);
    assert(Math.abs(length-r.totalLength)<1,tag);
    for(const entry of r.items)assert.equal(leaf(entry.item.itemReference.pathName),'Desc_'+code+'_C',tag);
    report.freight[tag]={from,to,code,metres:r.totalLength/100,inTransit:r.items.length};
   }
  }
  console.log(report.connections);
  }
 }
 report.stamps.push({name,counts,objects:issued.length,cost});
 console.log(name,issued.length,'matched');
}

if(!progress){
 assert.equal(report.stamps.length,builds.length);
 assert.equal(report.machines.length,builds.some(b=>b.runs)?(site==='e1'&&!fitted?1:3):0);
 const digest=p=>createHash('sha256').update(fs.readFileSync(p)).digest('hex');
 const verification={site:frame.id,source:report.source,saveHash:digest(file),frameHash:digest(root+source+'frame.json'),
   parts:frame.pads.length+frame.members.length,stamps:frame.tiles.map(t=>t.name),cost:frame.cost};
 assert.equal(report.stamps.slice(0,frame.tiles.length).reduce((a,b)=>a+b.objects,0),verification.parts);
 fs.writeFileSync(root+'commission/frames-verified.json',JSON.stringify(verification,null,2)+'\n');
 fs.writeFileSync(root+'commission/'+site+'-asbuilt.json',JSON.stringify(report,null,2)+'\n');
}
console.log('Verified',report.stamps.length,'stamps,',rows.length,'elements',report.saved);
