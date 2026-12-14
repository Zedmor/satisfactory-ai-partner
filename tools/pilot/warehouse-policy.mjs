// Capture the real actor IDs of the commissioned HM-1. Run only once the test session and correct plan are loaded.
import {loadGameData} from '../planner/savelib.mjs';
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
const [folder,out]=process.argv.slice(2);
import {filters} from './hub-filters.mjs';
const ref=filters(folder);
const gd=loadGameData().gameData;
const [storage,factory,station,splitters,session]=await Promise.all(['getStorageInv','getFactory','getTrainStation','getSplitterMerger','getSessionInfo'].map(async endpoint=>(await fetch('http://127.0.0.1:8080/'+endpoint,{signal:AbortSignal.timeout(15000)})).json()));
assert.equal(session.SessionName,'test');
function at(rows,x,y,z){
 const found=rows.filter(v=>Math.hypot(v.location.x/100-x,v.location.y/100-y,v.location.z/100-z)<.1);
 assert.equal(found.length,1,[x,y,z].join());return found[0];
}
const plan={session:'test',departure:at(storage,740,-940,102).ID,arrival:at(storage,1024,-760,136).ID,lines:[]};
// Stage only outstanding orders. Rerun on milestone purchase to release the extra floors.
if(process.argv.includes('--phase4')){
 const tech=await (await fetch('http://127.0.0.1:8080/getSchematics',{signal:AbortSignal.timeout(8000)})).json();
 plan.orders=[];
 for(const [id,want] of [
  ['Schematic_7-5_C',{'Alclad Aluminum Sheet':200,'Aluminum Casing':400,Computer:200,Plastic:1000}],
  ['Schematic_7-2_C',{'Alclad Aluminum Sheet':200,'Encased Industrial Beam':400,'Reinforced Iron Plate':600}]
 ]){
  const entry=tech.find(t=>t.ID===id);
  assert.equal(typeof entry.Purchased,'boolean');
  if(entry.Purchased)continue;
  assert.deepEqual(Object.fromEntries(entry.Cost.map(p=>[p.Name,p.Amount])),want);
  plan.orders.push({id,name:entry.Name,items:want});
 }
}
// Reserve minimums at each existing dock. Machine withdrawals use sustained blocked
// outputs, with a separate downstream-full rule for the surveyed plastic branch.
const settings=[
 ['Concrete',2147106022,2000,3000],
 ['Steel Beam',2147195874,1400,1200],
 ['Steel Pipe',2144276355,1200,800],
 ['Encased Industrial Beam',2147456999,700,500],
 ['Iron Plate',2147387813,1200,800],
 ['Quickwire',2146365857,3000,1500],
 ['Copper Sheet',2147057848,1000,600],
 ['Rubber',2147224626,1000,400],
 ['Motor',2146985271,150,100],
 ['Wire',2147155856,0,500],
 ['Cable',2147142554,0,400],
 ['Iron Rod',2147053525,0,400],
 ['Reinforced Iron Plate',2147156540,0,200],
 ['Modular Frame',2146833949,0,50],
 ['Rotor',2147138771,0,100],
 ['Plastic',2147436446,0,200],
 ['Copper Ingot',2147191693,0,100],
 ['Computer',2147401892,0,50]
];
if(ref.some(t=>t.item==='Screws')){
 settings.unshift(['Screws',2146992736,7500,6000]);
 plan.relief=true;
 plan.surplus=true;
}
if(ref.length===46){
 const nuclear=(await (await fetch('http://127.0.0.1:8080/getSchematics',{signal:AbortSignal.timeout(8000)})).json())
   .find(t=>t.ID==='Schematic_8-1_C');
 assert.equal(typeof nuclear.Purchased,'boolean');
 if(!nuclear.Purchased)settings.find(row=>row[0]==='Cable')[3]+=1000;
 settings.push(['Heavy Modular Frame',2146929165,0,nuclear.Purchased?50:200],['Supercomputer',2147447445,0,50]);
}
for(const [name,num,reserve,target] of settings){
 const src=[...storage,...factory,...station.flatMap(s=>s.CargoInventory)].find(o=>o.ID.endsWith('_'+num));
 assert(src,name);
 const item=Object.values(gd.items).find(o=>o.displayName===name);
 const stack=item.stackSize;
 const bins=ref.filter(v=>v.item===name).map(({x,y,z,inlet,bin})=>{
  const gate=at(splitters,x,y,z);
  assert(gate.Splitter.Center.includes('Overflow')&&gate.Splitter.Right.includes(name));
  const actual=at(storage,x+(x<1012?6.5:-6.5),y,z-5).ID;
  if(inlet && name==='Screws'){
   assert.equal(actual,bin);
   assert.equal(gate.ID,inlet);
   assert.deepEqual(gate.Splitter,{Left:[name],Center:['Overflow'],Right:[name]});
  }else if(inlet){
   assert.equal(actual,bin);
   assert.equal(gate.ID,inlet);
   assert.deepEqual(gate.Splitter,{Left:['None'],Center:['Overflow'],Right:[name]});
   assert(src.IsConfigured && src.production.some(p=>p.Name===name && p.ClassName===item.className));
  }
  return actual;
 });
 assert.equal(bins.length,2);
 const extra=(plan.orders||[]).reduce((n,o)=>n+(o.items[name]??0),0);
 const line={item:item.className,stack,reserve,target:target+extra,source:src.ID,bins};
 const candidates={'Plastic':[2147216287],'Reinforced Iron Plate':[2147406623,2146665913]}[name];
 if(candidates)line.alternates=candidates.map(number=>{
  const actor=factory.find(m=>m.ID.endsWith('_'+number));
  assert(actor?.IsConfigured && actor.production.some(p=>p.Name===name),name);
  return actor.ID;
 });
 plan.lines.push(line);
}
fs.writeFileSync(out,JSON.stringify(plan,null,2)+'\n');
console.log(plan.departure,plan.arrival,plan.lines.length);
