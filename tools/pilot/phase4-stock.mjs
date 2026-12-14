// Read-only census of the installed Phase 4 lines in one stable save.
// Include every in-flight part, including shared north freight awaiting credit.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {parseSave, leaf, cls, val} from '../planner/savelib.mjs';

const file=process.argv[2];
const digest=()=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const hash=digest();
const world=parseSave(file);
assert.equal(world.header.sessionName,'test');
const all=world.objs;
function single(rows,what){
  assert.equal(rows.length,1,what);
  return rows[0];
}
const actors=new Map();
for(const a of all)if(a.transform && cls(a).startsWith('Build_')){
  const key=leaf(a.instanceName);
  assert(!actors.has(key));
  actors.set(key,a);
}
function instance(id){
  return single([...actors.values()].filter(o=>o.instanceName.endsWith('_'+id)),'Actor '+id);
}
const phase=single(all.filter(o=>cls(o)==='BP_GamePhaseManager_C'),'Phase manager');
const handover=process.argv[4]==='--handover';
assert.equal(leaf(val(phase,'mCurrentGamePhase').pathName),handover?'GP_Project_Assembly_Phase_4':'GP_Project_Assembly_Phase_3');
assert.equal(leaf(val(phase,'mTargetGamePhase').pathName),handover?'GP_Project_Assembly_Phase_5':'GP_Project_Assembly_Phase_4');
const paid={};
for(const p of val(phase,'mTargetGamePhasePaidOffCosts',[])){
  const item=leaf(val(p,'ItemClass').pathName);
  assert(!Object.hasOwn(paid,item));
  paid[item]=val(p,'amount');
}
const actor=(s)=>s.split('.').at(-2);
const paths=new Map();
for(const o of all){
  const c=o.specialProperties;
  if(!c?.beltsInChain)continue;
  const from=val(world.byName.get(c.firstBelt.pathName+'.ConveyorAny0'),'mConnectedComponent')?.pathName;
  const to=val(world.byName.get(c.lastBelt.pathName+'.ConveyorAny1'),'mConnectedComponent')?.pathName;
  if(!from||!to)continue;
  const route=actor(from)+'>'+actor(to);
  if(!paths.has(route))paths.set(route,[]);
  paths.get(route).push(c);
}
const segments=new Set();
function chain(start,end){
  const key=leaf(start.instanceName)+'>'+leaf(end.instanceName);
  const c=single(paths.get(key)||[],key);
  let output;
  for(const {beltRef} of [...c.beltsInChain].sort((a,b)=>a.startsAtLength-b.startsAtLength)){
    const b=beltRef.pathName;
    assert(!segments.has(b),'Duplicated segment');
    segments.add(b);
    const inlet=b+'.ConveyorAny0';
    const peer=val(world.byName.get(inlet),'mConnectedComponent').pathName;
    if(output)assert.equal(peer,output);
    else assert.equal(actor(peer),leaf(start.instanceName));
    assert.equal(val(world.byName.get(peer),'mConnectedComponent').pathName,inlet);
    output=b+'.ConveyorAny1';
  }
  const port=val(world.byName.get(output),'mConnectedComponent').pathName;
  assert.equal(actor(port),leaf(end.instanceName));
  assert.equal(val(world.byName.get(port),'mConnectedComponent').pathName,output);
  return c.items.map(i=>leaf(i.item.itemReference.pathName));
}
function inventory(o,k){
  const inv=world.byName.get(val(o,k).pathName);
  assert(inv&&actor(inv.instanceName)===leaf(o.instanceName),'Missing inventory');
  const result=[];
  for(const v of val(inv,'mInventoryStacks',[])){
    const n=val(v,'NumItems',0);
    assert(Number.isInteger(n)&&n>=0&&n<=500);
    if(n)result.push(...Array(n).fill(leaf(val(v,'Item').itemReference.pathName)));
  }
  return result;
}
const machines={
 T1:[2147442669,'MotorTurbo'],T2:[2147123396,'SpaceElevatorPart_8'],
 C7:[2146979627,'PressureConversionCube'],C8:[2146913520,'SpaceElevatorPart_9'],
 N2:[2146934711,'FusedModularFrame'],N3:[2145915192,'CoolingSystem'],C6:[2147230559,'CopperDust']
};
const machine=k=>instance(machines[k][0]);
for(const [key,[,recipe]] of Object.entries(machines))
  assert.equal(leaf(val(machine(key),'mCurrentRecipe').pathName),'Recipe_'+recipe+'_C');
const gas=[];
for(const [node,source,site,port]of [[40,2147262596,'N2','PipeInputFactory'],[42,2147260805,'N3','PipeInputFactory1']]){
  const head=instance(source),unit=machine(site);
  assert.equal(leaf(val(head,'mExtractableResource').pathName),'BP_FrackingSatellite'+node);
  const a=head.instanceName+'.FGPipeConnectionFactory',b=unit.instanceName+'.'+port;
  const net=val(world.byName.get(a),'mPipeNetworkID');
  assert(Number.isInteger(net)&&net>=0);
  assert.equal(val(world.byName.get(b),'mPipeNetworkID'),net);
  const network=single(all.filter(o=>cls(o)==='FGPipeNetwork'&&val(o,'mPipeNetworkID')===net),'Nitrogen network');
  assert.equal(leaf(val(network,'mFluidDescriptor').pathName),'Desc_NitrogenGas_C');
  const parts=new Set(val(network,'mFluidIntegrantScriptInterfaces').map(o=>o.pathName));
  assert(parts.has(b) && (parts.has(a)||parts.has(head.instanceName)));
  // Walk matching, reciprocal pipe connections. Separate ports at machines
  // cannot connect water and nitrogen or bridge a disconnected network.
  const edges=new Map();
  for(const o of all){
    if(val(o,'mPipeNetworkID')!==net)continue;
    const peer=val(o,'mConnectedComponent')?.pathName;
    if(!peer)continue;
    const other=world.byName.get(peer);
    assert.equal(val(other,'mConnectedComponent').pathName,o.instanceName);
    assert.equal(val(other,'mPipeNetworkID'),net);
    const vertex=s=>parts.has(s)?s:s.slice(0,s.lastIndexOf('.'));
    const u=vertex(o.instanceName),v=vertex(peer);
    if(!edges.has(u))edges.set(u,new Set());
    edges.get(u).add(v);
  }
  const visited=new Set([parts.has(a)?a:head.instanceName]);
  for(const u of visited)for(const v of edges.get(u)||[])visited.add(v);
  assert(visited.has(b),'Disconnected outlet '+node);
  gas.push({node,site,net,connected:visited.size,clock:val(unit,'mCurrentPotential',1)});
}
assert.notEqual(gas[0].net,gas[1].net);
const storage=o=>inventory(o,'mStorageInventory');
const count=(items,code)=>items.filter(x=>x===code).length;
function dedicated(items,code){
  assert(items.every(x=>x===code),'Other cargo on '+code);
  return items.length;
}
function dock(site,id,item){
  const u=machine(site),bin=instance(id);
  return {output:dedicated(inventory(u,'mOutputInventory'),item),belt:dedicated(chain(u,bin),item),bin:dedicated(storage(bin),item)};
}
const input=(site,id,item)=>{
  const u=machine(site),bin=instance(id);
  return {bin:dedicated(storage(bin),item),belt:dedicated(chain(bin,u),item),inlet:count(inventory(u,'mInputInventory'),item)};
};
const north=instance(2146461260),tower=instance(2147315430);
assert.equal(cls(tower),'Build_SpaceElevator_C');
const freight=[...storage(north),...chain(north,tower),...inventory(tower,'mInputInventory')];
assert(freight.every(x=>/^Desc_SpaceElevatorPart_[89]_C$/.test(x)));
if(handover){
  assert.equal(freight.length,0,'Check the shared elevator inlet');
  assert(Object.values(paid).every(n=>n===0),'New campaign already started');
}
const outputs={};
for(const [site,id,sku] of [['T1',2147442579,'MotorLightweight'],['T2',2147123306,'SpaceElevatorPart_8'],
  ['C7',2146979558,'PressureConversionCube'],['C8',2146892724,'SpaceElevatorPart_9'],
  ['N2',2146934603,'ModularFrameFused'],['N3',2145915062,'CoolingSystem'],['C6',2147230557,'CopperDust']]){
  const item='Desc_'+sku+'_C';
  outputs[site]=dock(site,id,item);
  if(site==='T2'||site==='C8')outputs[site].north=count(freight,item);
  if(site==='C6'||site==='C7'){
    const {belt,inlet}=input('C8',id,item);
    Object.assign(outputs[site],{feed:belt,inlet});
  }
}
const lanes={};
for(const [name,{receiver,sku}] of Object.entries(JSON.parse(process.argv[3]))){
  lanes[name]=input(name.slice(0,2),receiver,sku);
}
assert.equal(hash,digest());
console.log(JSON.stringify({hash,at:Number(world.header.saveDateTime)/1000,play:world.header.playDurationSeconds,
  gas,paid,outputs,lanes,segments:segments.size}));
