// Correlate paid construction with the current save and measured initial fill.
import {parseSave,cls,leaf,loadGameData} from '../planner/savelib.mjs';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import {basename} from 'node:path';
import assert from 'node:assert/strict';
const base=new URL('../planner/runs/n1/commission/',import.meta.url);
const read=(name)=>JSON.parse(fs.readFileSync(new URL(name+'.json',base)));
const rows=(name)=>fs.readFileSync(new URL(name+'.jsonl',base),'utf8').trim().split('\n').map(JSON.parse);
const file=process.argv[2];
const sha=()=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const hash=sha();
const world=parseSave(file);
assert.equal(world.header.sessionName,'test');
const objects=new Map(world.objs.filter(o=>o.transform).map(o=>[leaf(o.instanceName),o]));
const {gameData:gd}=loadGameData();
const placements=[],wires=[],bill={};
function debit(delta){
 for(const [id,n] of Object.entries(delta)){
  assert(Number.isInteger(n)&&n>0);
  const name=gd.items[id].displayName;
  bill[name]=(bill[name]||0)+n;
 }
}
function installed(name,type,node) {
 const receipt=read(name), id=receipt.result.actor, obj=objects.get(id);
 assert.equal(receipt.result.state,'built');
 assert(obj&&cls(obj)===type,'Missing '+id);
 assert.deepEqual(receipt.delta,Object.fromEntries(gd.buildings[type].buildCost.map(k=>[k.itemClassName,k.amount])));
 const xyz=['x','y','z'].map(k=>obj.transform.translation[k]/100);
 assert(xyz.every((v,i)=>Math.abs(v-receipt.result.position_cm['xyz'[i]]/100)<.02));
 if(node)assert.equal(obj.properties.mExtractableResource.value.pathName.split('.').at(-1),node);
 if(type==='Build_FrackingExtractor_C'){
  const q=obj.transform.rotation;
  assert(Math.abs(2*Math.atan2(q.z,q.w)*180/Math.PI+90)<.1);
 }
 debit(receipt.delta);
 placements.push({name,id,xyz,type,node,delta:receipt.delta});
 return id;
}
const press=installed('pressurizer','Build_FrackingSmasher_C','BP_FrackingCore6');
const route=['Build_PowerPoleMk1_C_2147293498'];
for(let j=1;j<=5;j++)route.push(installed('tower-'+j,'Build_PowerTower_C'));
route.push(press);
const heads=[40,42].map((n,j)=>installed('head-'+j,'Build_FrackingExtractor_C','BP_FrackingSatellite'+n));
const src=rows('kit');
assert.deepEqual(Object.fromEntries(src.map(q=>[q.item,q.moved])),read('pressurizer').delta);
assert.equal(src.find(q=>q.item==='Desc_ModularFrameLightweight_C').target,'Build_StorageContainerMk2_C_2146645565');
const powerEdges=new Map();
for(const o of objects.values())if(cls(o)==='Build_PowerLine_C'){
 const pair=['source','target'].map(k=>o.specialProperties?.[k]?.pathName?.split('.').slice(-2).join('.'));
 if(pair.every(Boolean))powerEdges.set(leaf(o.instanceName),pair);
}
for(let i=0;i<6;i++){
 const span=read('span-'+i);
 assert.equal(span.added.length,1);
 const id=span.added[0],ends=powerEdges.get(id);
 const ports=i===0?['PowerConnection','PowerConnection']:i===5?['PowerConnection','FGPowerConnection1']:['PowerTowerConnection','PowerTowerConnection'];
 assert.deepEqual([...ends].sort(),ports.map((p,k)=>route[i+k]+'.'+p).sort());
 assert.deepEqual(span.sources.map((s,j)=>s+'.'+span.ports[j]).sort(),[...ends].sort());
 assert.deepEqual(span.after,span.before.map(v=>v+1));
 assert.equal(Object.keys(span.charge).join(','),'Desc_Cable_C');
 debit(span.charge);
 wires.push({id,ends,xyz:span.xyz,length:span.length,charge:span.charge});
}
assert.equal(new Set([...placements,...wires].map(r=>r.id)).size,14);
let prev='Build_TrainStation_C_2147179690';
for(const n of [3501,3500,3499,3498]){
 const next='Build_PowerPoleMk1_C_214729'+n;
 assert([...powerEdges.values()].some(p=>p.some(v=>v.startsWith(prev+'.'))&&p.some(v=>v.startsWith(next+'.'))));
 prev=next;
}
const samples=rows('gas-samples');
const gas=heads.map((id,j)=>{
 const amounts=samples.map(s=>{
  const node=s.nodes.find(n=>n.ID===placements[j+6].node);
  assert(node.Exploited&&node.Purity==='Pure');
  const row=s.heads.find(h=>h.ID===id);
  assert.equal(row.Recipe,'Nitrogen Gas');
  return row.production[0];
 });
 assert(amounts[0].Amount<amounts.at(-1).Amount&&amounts.at(-1).Amount===50);
 assert(amounts[0].CurrentProd>0);
 return {id,rate:amounts[0].CurrentProd,capacity:amounts[0].MaxProd,fill:amounts.at(-1).Amount,port:read('gas-'+j).ports.FGPipeConnectionFactory};
});
const readings=rows('grid-readings');
const active=readings.filter(s=>s.at>=samples[0].time);
assert(active.length>=10&&active.every(s=>s.AssociatedCircuits.includes(3)&&!s.FuseTriggered));
const grid={samples:active.length,from:active[0].at,until:active.at(-1).at,
 lowMarginMW:Math.min(...active.map(s=>s.PowerCapacity-s.PowerConsumed)),minBattery:Math.min(...active.map(s=>s.BatteryPercent))};
assert.equal(sha(),hash);
const report={save:basename(file),hash,session:'test',placements,wires,gas,grid,bill,
 length:wires.reduce((a,w)=>a+w.length,0),status:'Initial fill verified; trunk and delivery outstanding'};
fs.writeFileSync(new URL('as-built.json',base),JSON.stringify(report,null,2)+'\n');
console.log(report.save,placements.length,wires.length,bill,grid);
