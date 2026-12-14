// Live commissioning check. Read only. Coordinates and labels come from the issued sort plan.
import {readFileSync,appendFileSync} from 'node:fs';
import assert from 'node:assert/strict';
import {join} from 'node:path';
const [policy,folder,log]=process.argv.slice(2);
const cfg=JSON.parse(readFileSync(policy));
import {filters} from './hub-filters.mjs';
const ref=filters(folder);
const [session,stores,flow,plants,stations,grid,stats,poles,gen]=await Promise.all(
  ['getSessionInfo','getStorageInv','getSplitterMerger','getFactory','getTrainStation','getPower','getProdStats','getPowerPoles','getGenerators']
  .map(async k=>{let r=await fetch('http://127.0.0.1:8080/'+k,{redirect:'error',signal:AbortSignal.timeout(12000)});assert(r.ok,k);return r.json()}));
assert.equal(session.SessionName,cfg.session);
const at=(rows,x,y,z)=>rows.find(v=>Math.hypot(v.location.x/100-x,v.location.y/100-y,v.location.z/100-z)<.05);
const overflow={};
const errors=[],bins=stores.filter(v=>v.location.x>=99900&&v.location.x<=102500&&v.location.y>-92900&&v.location.y<-76800&&[14800,16000].includes(Math.round(v.location.z)));
const bay=new Map(),stock={},inventory=rows=>Object.fromEntries(rows.map(row=>[row.Name,row.Amount]));
for(const {x,y,z,item,inlet,bin} of ref){
 const gate=at(flow,x,y,z),box=at(bins,x+(x<1012?6.5:-6.5),y,z-5);
 if(!gate?.Splitter?.Center?.includes('Overflow')||!gate?.Splitter?.Right?.includes(item))errors.push('gate '+item);
 if(inlet && (inlet!==gate?.ID || bin!==box?.ID || gate?.Splitter?.Left?.[0]!== (item==='Screws'?'Screws':'None')))errors.push('field inlet '+inlet);
 if(!box||bay.has(box.ID))errors.push('bin '+item);else bay.set(box.ID,item);
}
if(cfg.lines.length!==18+(ref.length-42)/2+Number(ref.some(t=>t.item==='Screws'))||bins.length!==48)errors.push('count mismatch');
for(const b of bins)for(const i of b.Inventory){
 if(['Build_StorageContainerMk2_C_2147267457','Build_StorageContainerMk2_C_2147267458'].includes(b.ID)){
  overflow[i.Name]=(overflow[i.Name]||0)+i.Amount;
  continue;
 }
 if(bay.get(b.ID)!==i.Name)errors.push('unexpected '+i.Name+' in '+b.ID);
 stock[i.Name]=(stock[i.Name]||0)+i.Amount;
}
const entities=new Map([...stores,...plants,...stations.flatMap(x=>x.CargoInventory)].map(o=>[o.ID,o]));
const lines=cfg.lines.map(l=>{
 const s=entities.get(l.source),name=bay.get(l.bins[0]);
 if(!name||l.bins[1]===l.bins[0]||name!==bay.get(l.bins[1])||!s||stats.find(i=>i.Name===name)?.ClassName!==l.item)errors.push('policy '+l.item);
 const sources=new Set([l.source]);
 for(const id of l.alternates??[]){
  const other=entities.get(id);
  if(sources.has(id)||!other?.IsConfigured||!other.production?.some(p=>p.Name===name&&p.ClassName===l.item))errors.push('alternate '+l.item+' '+id);
  sources.add(id);
 }
 const sum=(s?.Inventory??s?.OutputInventory??[]).filter(i=>i.ClassName===l.item).reduce((a,i)=>a+i.Amount,0);
 return [name,stock[name]||0,l.target,sum,l.reserve];
});
const feeder=poles.filter(p=>[[780,-948],[836,-948],[900,-948],[964,-948],[1012,-932]].some(([x,y])=>Math.hypot(p.location.x/100-x,p.location.y/100-y)<1));
const power=grid.map(g=>({circuit:g.AssociatedCircuits[0],MW:Math.round(g.PowerConsumed),capacity:g.PowerCapacity,peak:g.PowerMaxConsumed,trip:g.FuseTriggered}));
const ports=['departure','arrival'].map(k=>inventory(entities.get(cfg[k]).Inventory));
const projects=(cfg.orders??[]).map((o,index)=>{
 const missing={};
 for(const name of Object.keys(o.items)){
  const need=cfg.orders.slice(0,index+1).reduce((n,p)=>n+(p.items[name]??0),0);
  if(need>(stock[name]??0))missing[name]=need-(stock[name]??0);
 }
 return {name:o.name,missing};
});
const outcome={time:new Date().toISOString(),paused:session.IsPaused,bins:bins.length,filters:ref.length,errors,stock,overflow,ports,projects,lines,power,
 feeder:feeder.map(p=>[p.location.x/100,p.location.y/100,p.Connections,p.CircuitID]),
 machines:[plants.filter(p=>p.IsProducing).length,plants.length],coal:gen.filter(g=>g.Name.includes('Coal')).map(g=>Math.round(g.DynamicProdCapacity)),
 rates:stats.filter(v=>v.CurrentProd>0||v.CurrentConsumed>0).map(v=>[v.Name,+v.CurrentProd.toFixed(1),+v.CurrentConsumed.toFixed(1)])};
if(log)appendFileSync(log,JSON.stringify(outcome)+'\n');
console.log(JSON.stringify({...outcome,rates:outcome.rates.filter(([,p,c])=>p+1<c)}));
if(errors.length||session.IsPaused||grid.some(g=>g.FuseTriggered))process.exitCode=1;
