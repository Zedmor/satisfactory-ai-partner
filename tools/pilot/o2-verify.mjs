// Reconcile live receipts with saved, named endpoints before removing the old crossing.
import fs from 'node:fs';
import {basename} from 'node:path';
import assert from 'node:assert/strict';
import {parseSave,cls,leaf} from '../planner/savelib.mjs';
import {createHash} from 'node:crypto';
const root=new URL('../planner/runs/o2/commission/',import.meta.url);
const read=name=>JSON.parse(fs.readFileSync(new URL(name+'.json',root),'utf8'));
const [file,phase]=process.argv.slice(2);
assert(['bypass','clear','extractor'].includes(phase));
const fingerprint=()=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const hash=fingerprint();
const s=parseSave(file);
assert.equal(s.header.sessionName,'test');
const records=new Map(s.objs.filter(o=>o.transform).map(o=>[leaf(o.instanceName),o]));
const A='Build_PowerPoleMk1_C_2147031960',B='Build_PowerPoleMk1_C_2147206395';
const pole=read('west-pole');
const C=pole.result.actor, old='Build_PowerLine_C_2147030303';
assert.deepEqual(pole.delta,{Desc_Wire_C:3,Desc_Cement_C:1,Desc_IronRod_C:1});
const at=(id,xyz)=>{
 const t=records.get(id)?.transform.translation;
 assert(t&&Math.hypot(t.x-xyz[0],t.y-xyz[1],t.z-xyz[2])<2,'Missing or moved '+id);
};
at(C,[47700,-6700.45,13179.96]);
const spans={};
function match(id,from,to) {
 const w=records.get(id);
 assert(w&&cls(w)==='Build_PowerLine_C','Missing wire '+id);
 const ends=['source','target'].map(k=>w.specialProperties[k]?.pathName?.split('.').at(-2));
 assert.deepEqual(ends.sort(),[from,to].sort());
 spans[id]=[from,to];
}
for(const [leg,a,b,n] of [['western-leg',A,C,2],['northern-leg',C,B,1]]){
 const issue=read(leg);
 assert.equal(issue.epoch,pole.epoch);
 assert.deepEqual(issue.charge,{Desc_Cable_C:n});
 assert.equal(issue.added.length,1);
 match(issue.added[0],a,b);
}
if(phase==='bypass')match(old,A,B);
else assert(!records.has(old),'Original span still present');
match('Build_PowerLine_C_2147450465','Build_PipeHyperStart_C_2147451161',A);
match('Build_PowerLine_C_2147029478',B,'Build_PowerPoleMk1_C_2147205862');
at('Build_OilPump_C_2147361227',[49638.54,655.76,13149.62]);
if(phase==='extractor'){
 const pump=read('extractor');
 at(pump.result.actor,[49403.65,-4743.89,13191.50]);
 assert.deepEqual(pump.delta,{Desc_Motor_C:15,Desc_SteelPlateReinforced_C:20,Desc_Cable_C:60});
}
assert.equal(fingerprint(),hash,'Save changed during read');
const evidence={session:s.header.sessionName,epoch:pole.epoch,phase,save:basename(file),sha256:hash,spans};
fs.writeFileSync(new URL('verified-'+phase+'.json',root),JSON.stringify(evidence,null,2)+'\n');
console.log(phase,basename(file),Object.keys(spans).length,'power spans verified');
