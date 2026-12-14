// Correlate paid construction with the current save and the G5 or G6 line design.
import {parseSave,cls,leaf,loadGameData} from '../planner/savelib.mjs';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import {basename} from 'node:path';
import assert from 'node:assert/strict';
const east=process.argv.includes('--east');
const base=new URL(east?'../planner/runs/g6/commission/':'../planner/runs/g5/commission/',import.meta.url);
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
 debit(receipt.delta);
 placements.push({name,id,xyz,type,node,delta:receipt.delta});
 return id;
}

const ids={},research={};
if(east){
 const design=read('design-B');
 assert.equal(design.world,world.header.sessionName);
 assert.deepEqual(design.rating,[300,600,900]);
 ids.Feed='Build_PowerPoleMk1_C_2147133818';
 const nodes={G61:'BP_ResourceNodeGeyser14',G62:'BP_ResourceNodeGeyser19'};
 const types={T1:'PowerTower',T2:'PowerTower',P1:'PowerPoleMk1',P2:'PowerPoleMk1',G61:'GeneratorGeoThermal',G62:'GeneratorGeoThermal'};
 for(const [tag,kind] of Object.entries(types)){
   const [type,,xyz]=design.parts[tag];
   assert.equal(type,kind);
   assert.equal(read(tag).epoch,design.epoch);
   ids[tag]=installed(tag,'Build_'+kind+'_C',nodes[tag]);
   assert(Math.hypot(...placements.at(-1).xyz.map((v,i)=>v-xyz[i]))<.25);
   if(nodes[tag]){
     const res=design.nodes.find(v=>v.ID===nodes[tag]);
     assert.equal(res.Purity,tag==='G61'?'Pure':'Normal');
     assert.equal(res.Exploited,false);
   }
 }
 assert.equal(new Set(placements.map(p=>p.id)).size,6);
}else{
const design=read('design'), nodeRows=read('geysers');
assert.equal(design.world,world.header.sessionName);
assert.deepEqual(design.rating,[600,1200,1800]);
ids.N1=design.source;
for(const [tag,u] of Object.entries(design.units)){
  assert.equal(read(tag).epoch,design.epoch);
  const cls=u.recipe.replace('Recipe_','Build_');
  ids[tag]=installed(tag,cls,u.node);
  const last=placements.at(-1);
  assert(Math.hypot(...last.xyz.map((v,i)=>v-u.xyz[i]))<.25);
  if(u.node){
    const res=nodeRows.find(v=>v.ID===u.node);
    assert.equal(res.Purity,'Pure');
    assert.equal(res.Exploited,false);
  }
}
assert.equal(placements.length,8);
assert.equal(new Set(placements.map(p=>p.id)).size,8);
const tech=read('mam-start');
assert.equal(tech.network,'BPD_ResearchTree_Caterium_C');
for(const item of read('mam-plan').Cost){
 const delta=tech.before.items[item.ClassName]-(tech.after.items[item.ClassName]||0);
 assert.equal(delta,item.Amount);
 research[item.Name]=delta;
}
}
const powerEdges=new Map();
for(const o of objects.values())if(cls(o)==='Build_PowerLine_C'){
 const pair=['source','target'].map(k=>o.specialProperties?.[k]?.pathName?.split('.').slice(-2).join('.'));
 if(pair.every(Boolean))powerEdges.set(leaf(o.instanceName),pair);
}

const trunk=['N1','T1','T2','T3','T4','T5'];
const crossing=[['Feed','T1'],['T1','T2'],['T2','P1'],['P1','P2'],['P2','G61'],['P2','G62']];
const count=east?crossing.length:8;
for(let i=1;i<=count;i++){
 if(process.argv.includes('--units'))continue;
 const span=read('wire-'+i);
 const [a,b]=east?crossing[i-1]:i<=5?[trunk[i-1],trunk[i]]:['G5'+(i-5),'T5'];
 const high=east?i===2:i<=5;
 const port=high?'PowerTowerConnection':'PowerConnection';
 assert.deepEqual(span.sources,[ids[a],ids[b]]);
 assert.deepEqual(span.ports,[port,port]);
 assert.equal(span.added.length,1);
 const id=span.added[0],ends=powerEdges.get(id);
 assert(ends && ends.every(Boolean),'Missing wire '+id);
 assert.deepEqual([...ends].sort(),span.sources.map(v=>v+'.'+port).sort());
 assert.deepEqual(span.after,span.before.map(n=>n+1));
 assert(span.length<(high?(east?207:225):96));
 if(east){
   const design=read('design-B');
   assert.equal(span.epoch,design.epoch);
   assert(Math.abs(span.length-design.links[i-1][2])<.15);
   for(const [k,t] of [a,b].entries()){
     const o=objects.get(ids[t]),v=o.transform.translation;
     const offset=t==='Feed'||t.startsWith('P')?[0,0,7]:t.startsWith('G')?[-2.7,4.85,10.4]:[0,0,high?27.7:12.1];
     const err=offset.map((x,i)=>v['xyz'[i]]/100+x-span.xyz[k][i]);
     assert(Math.hypot(...err)<.03,'Socket offset '+t);
   }
 }
 assert.equal(Object.keys(span.charge).join(','),'Desc_Cable_C');
 assert(Math.abs(Math.hypot(...span.xyz[0].map((v,i)=>v-span.xyz[1][i]))-span.length)<.01);
 debit(span.charge);
 wires.push({id,ends,xyz:span.xyz,length:span.length,charge:span.charge});
}
assert.equal(new Set(wires.map(w=>w.id)).size,wires.length);
if(east && wires.length===count){
 const expected=read('design-B').initial;
 for(const [,p,r] of rows('issues')){
    assert.equal(r.item,p.item);
    assert.equal(r.moved,p.lot??r.quantity);
    expected[r.item]=(expected[r.item]||0)+r.moved;
 }
 for(const r of [...placements,...wires]){
   for(const [k,n] of Object.entries(r.delta??r.charge)){
     expected[k]-=n;
     assert(expected[k]>=0,'Missing stock for '+k);
     if(!expected[k])delete expected[k];
   }
 }
 assert.deepEqual(expected,read('final-bag'));
}
assert.equal(sha(),hash);
const report={save:basename(file),hash,saved:fs.statSync(file).mtime.toISOString(),research,placements,wires,bill};
console.log(report.save,placements.length,wires.length,bill,research);
const output=wires.length===count?'as-built':'equipment';
fs.writeFileSync(new URL(output+'.json',base),JSON.stringify(report,null,1)+'\n');
