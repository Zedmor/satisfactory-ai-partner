// Offline reconciliation for the first 50 of each Tier 8 product.
// Use the post-delivery archive, not a later save with more arrivals.
import {parseSave,cls,val} from '../planner/savelib.mjs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync} from 'node:fs';

const file=process.argv[2];
const world=parseSave(file);
assert.equal(world.header.sessionName,'test');
const receipt={sha256:createHash('sha256').update(readFileSync(file)).digest('hex'),bays:{}};
const short=o=>o.split('.').at(-1);
const chains=world.objs.filter(o=>cls(o).includes('ConveyorChain') && o.specialProperties?.items);
for(const [key,code,bin,merger,stop,branches] of [
 ['2B02','Desc_ComputerSuper_C',7420,7402,7401,[7364,7367,7366]],
 ['2B03','Desc_ModularFrameHeavy_C',7422,7406,7405,[7370,7373,7372]]
]){
 const totals={pickable:0,dispatch:0,sorting:0};
 const parts=[];
 function add(actor,n,group){
  if(n>0){parts.push({actor,n,group});totals[group]+=n}
 }
 for(const o of world.objs){
  const match=o.instanceName.match(/\.(Build_\w+_C_214726(\d{4}))\.StorageInventory$/);
  if(!match)continue;
  const id=Number(match[2]);
  const n=val(o,'mInventoryStacks',[]).reduce((sum,s)=>{
   const {Item,NumItems}=s.properties;
   return sum+(short(Item.value.itemReference.pathName)===code?NumItems.value:0);
  },0);
  if(!n)continue;
  const group=[bin,bin-1].includes(id)?'pickable':[merger,stop].includes(id)?'dispatch':'sorting';
  if(group==='sorting')assert(match[1].startsWith('Build_ConveyorAttachmentSplitterSmart_C_'));
  add(match[1],n,group);
 }
 for(const o of chains){
  const v=o.specialProperties;
  const belt=short(v.firstBelt.pathName);
  const m=belt.match(/^Build_Conveyor(?:Belt|Lift)Mk4_C_214726(\d{4})$/);
  if(!m)continue;
  const n=v.items.filter(t=>short(t.item.itemReference.pathName)===code).length;
  add(belt,n,branches.includes(Number(m[1]))?'dispatch':'sorting');
 }
 assert.equal(totals.pickable+totals.dispatch+totals.sorting,50,key);
 assert(totals.pickable>0);
 receipt.bays[key]={code,...totals,parts};
 console.log(key,totals);
}
const path=new URL('../planner/runs/hm1-live/displays/first-tier8.json',import.meta.url);
if(process.argv.includes('--record'))writeFileSync(path,JSON.stringify(receipt,null,2)+'\n',{flag:'wx'});
else assert.deepEqual(receipt,JSON.parse(readFileSync(path)));
