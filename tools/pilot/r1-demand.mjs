// Gross planning requirement for the rocket and pasta chain.
// Includes one pressurizer and one accelerator. Warehouse stock is deliberately
// separate from gross demand, and delivery is read from the live elevator.
import {loadGameData} from '../planner/savelib.mjs';
import assert from 'node:assert/strict';
import fs from 'node:fs';
const {gameData:gd,resourceNodes}=loadGameData();
async function read(k){
 const r=await fetch('http://127.0.0.1:8080/get'+k,{signal:AbortSignal.timeout(10000)});
 assert(r.ok,k);
 return await r.json();
}
assert.equal((await read('SessionInfo')).SessionName,'test');
const [elevator]=await read('SpaceElevator'),tech=await read('Schematics');
const live=await read('ResourceNode');
const cores=resourceNodes.filter(n=>n.kind==='frackingCore'&&n.resourceClass==='Desc_NitrogenGas_C');
const dist=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y)/100;
const hall={x:126150,y:53600};
const core=cores.sort((a,b)=>dist(a,hall)-dist(b,hall))[0];
const ports=resourceNodes.filter(n=>n.resourceClass===core.resourceClass&&n.id!==core.id&&dist(core,n)<100).map(n=>{
 const v=live.find(x=>x.ID===n.id);
 assert(v&&dist(n,v.location)<1&&v.ClassName===core.resourceClass&&v.Purity.toLowerCase()===n.purity);
 return {id:n.id,purity:n.purity,available:!v.Exploited,xyz:['x','y','z'].map(k=>v.location[k]/100),distance:dist(hall,n)};
}).sort((a,b)=>a.distance-b.distance);
assert(ports.length>=2);
const totals={},allocations=[];
function need(item,count,source){
 assert(Number.isInteger(count)&&count>=0);
 totals[item]=(totals[item]||0)+count;
 allocations.push({item,count,source});
}
for(const item of ['Thermal Propulsion Rocket','Nuclear Pasta']){
 const v=elevator.CurrentPhase.find(x=>x.Name===item);
 assert(v,'Verify Phase 4');
 need(item,v.RemainingCost,'Elevator');
}
for(const number of ['8-2','8-4','8-5']){
 const t=tech.find(x=>x.ID==='Schematic_'+number+'_C');
 assert(t);
 if(!t.Purchased) for(const v of t.Cost)need(v.Name,v.RemainingCost,t.Name);
}
for(const build of ['Build_FrackingSmasher_C','Build_FrackingExtractor_C','Build_HadronCollider_C']){
 const b=gd.buildings[build];
 for(const k of b.buildCost)need(gd.items[k.itemClassName].displayName,k.amount*(build==='Build_FrackingExtractor_C'?2:1),b.displayName);
}
for(const name of ['Thermal Propulsion Rocket','Nuclear Pasta','Turbo Motor','Pressure Conversion Cube','Cooling System','Fused Modular Frame','Heat Sink','Radio Control Unit']){
 const recipes=Object.values(gd.recipes).filter(v=>v.displayName===name);
 assert.equal(recipes.length,1,name);
 const r=recipes[0];
 assert.equal(r.products[0].displayName,name);
 const cycles=Math.ceil((totals[name]||0)/r.products[0].amount);
 for(const i of r.ingredients)need(i.displayName,cycles*i.amount,name);
}
const output={when:new Date().toISOString(),basis:'Gross before stock credits. Rocket and pasta branches, remaining 8-2/4/5 payments, one well with two outlets and one accelerator. Excludes supporting buildings, pipes and logistics.',core,distance:dist(hall,core),ports,totals,allocations};
fs.writeFileSync(new URL('../planner/runs/r1/demand.json',import.meta.url),JSON.stringify(output,null,2)+'\n');
console.log(totals,output.distance,ports[0]);
