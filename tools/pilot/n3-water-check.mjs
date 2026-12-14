// Cross-check native placement and inventory receipts against the actual save and FRM.
import {parseSave,cls,leaf,loadGameData,val} from '../planner/savelib.mjs';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import {basename} from 'node:path';
import assert from 'node:assert/strict';
const base=new URL('../planner/runs/n3/commission/',import.meta.url);
const read=k=>JSON.parse(fs.readFileSync(new URL(k+'.json',base)));
const file=process.argv[2],sha=()=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const hash=sha(),world=parseSave(file),{gameData:gd}=loadGameData();
assert.equal(world.header.sessionName,'test');
const objs=new Map(world.objs.filter(o=>o.transform).map(o=>[leaf(o.instanceName),o]));
const xyz=p=>['x','y','z'].map(k=>p[k]/100);
const close=(a,b)=>assert(Math.hypot(...a.map((v,i)=>v-b[i]))<.03);
const bill={},placements=[];
for(const [name,type,node] of [['water-core','Build_FrackingSmasher_C','BP_FrackingCore13'],['water-outlet','Build_FrackingExtractor_C','BP_FrackingSatellite81']]){
 const r=read(name),id=r.result.actor,o=objs.get(id);
 assert.equal(r.result.state,'built');
 assert(o&&cls(o)===type);
 assert.equal(leaf(val(o,'mExtractableResource').pathName),node);
 assert.equal(val(o,'mCurrentPotential'),.25);
 const at=xyz(o.transform.translation);
 close(at,xyz(r.result.position_cm));
 assert.deepEqual(r.delta,Object.fromEntries(gd.buildings[type].buildCost.map(k=>[k.itemClassName,k.amount])));
 for(const [k,q] of Object.entries(r.delta)){
  const key=gd.items[k].displayName;
  bill[key]=(bill[key]||0)+q;
 }
 placements.push({type,node,id,at,delta:r.delta});
}
const span=read('water-feeder');
assert.equal(span.src,placements[0].id);
assert.equal(span.dst,'Build_PowerTower_C_2147317751');
assert.equal(cls(objs.get(span.dst)),'Build_PowerTower_C');
const expected=[span.src+'.FGPowerConnection1',span.dst+'.PowerConnection'].sort();
const wires=[...objs.values()].filter(o=>cls(o)==='Build_PowerLine_C'&&
 ['source','target'].map(k=>o.specialProperties?.[k]?.pathName?.split('.').slice(-2).join('.')).sort().join('|')===expected.join('|'));
assert.equal(wires.length,1);
const pair=span.sockets.map(xyz);
assert(Math.abs(Math.hypot(...pair[0].map((v,i)=>v-pair[1][i]))-span.length)<.01);
assert.deepEqual(span.charged,{Desc_Cable_C:2});
bill.Cable=span.charged.Desc_Cable_C;
const {activator:a,port,satellite:s}=read('water-source'),end=read('water-full');
assert(a.ID===span.src&&a.ManuSpeed===25&&a.Recipe==='Water'&&a.PowerInfo.CircuitID===3&&!a.PowerInfo.FuseTriggered);
assert(Math.abs(a.PowerInfo.PowerConsumed-24)<.1);
assert(s.ID===placements[1].node&&s.Exploited&&s.Name==='Water'&&s.Purity==='Pure');
assert(end.outlet.ID===placements[1].id&&end.outlet.production[0].Amount===50);
assert(!port.linked&&port.yaw===90);
close(xyz(port),placements[1].at.map((v,i)=>v+[0,1,3.75][i]));
const samples=fs.readFileSync(new URL('water-test.jsonl',base),'utf8').trim().split('\n').map(JSON.parse);
assert(samples.length>=12&&samples.every((r,i)=>r.id===placements[1].id&&r.clock===25&&r.running&&r.reserve>0&&
 Math.abs(r.max-30)<.01&&r.rate>29&&(!i||r.at>samples[i-1].at&&r.at-samples[i-1].at<12&&r.water>samples[i-1].water)));
assert(samples[0].water<=10&&samples.at(-1).water>=40&&end.time>samples.at(-1).at);
assert.equal(sha(),hash);
const evidence={session:'test',file:basename(file),hash,bill,placements,wire:{id:leaf(wires[0].instanceName),pair,length:span.length},port:xyz(port),
 samples:samples.length,rate:samples.reduce((t,s)=>t+s.rate,0)/samples.length,fill:50,spare:Math.min(...samples.map(s=>s.reserve)),power:a.PowerInfo.PowerConsumed};
fs.writeFileSync(new URL('water-asbuilt.json',base),JSON.stringify(evidence,null,2)+'\n');
console.log(evidence.bill,evidence.rate,evidence.spare,evidence.wire.id);
