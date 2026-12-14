// HM-1 stock remains separate from transit. Count each conveyor chain once,
// assigning it to the location of the last belt. Do not include the railway.
import {parseSave,leaf,val} from '../planner/savelib.mjs';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

const cfg=JSON.parse(fs.readFileSync(new URL('../planner/runs/hm1-live/displays/displays.json',import.meta.url)));
const bins=new Set(cfg.bays.flatMap(b=>b.bins??[]));
const names=new Map(cfg.bays.filter(b=>b.code).map(b=>[b.code,b.item]));
function snapshot(file){
 const save=parseSave(file);
 assert.equal(save.header.sessionName,cfg.session);
 const inside=new Set(save.objs.filter(o=>{
  const p=o.transform?.translation;
  return p && p.x>=99200 && p.x<=103200 && p.y>=-92800 && p.y<=-76800 && p.z>=14700 && p.z<17200;
 }).map(o=>leaf(o.instanceName)));
 for(const id of bins)assert(inside.has(id),'Check plan revision or missing bin '+id);
 const items={};
 function add(code,key,n){
  if(!names.has(code))return;
  const row=items[names.get(code)]??={sorted:0,belts:0,buffers:0};
  row[key]+=n;
 }
 for(const obj of save.objs){
  const actor=obj.instanceName.split('.').at(-2);
  if(inside.has(actor) && (bins.has(actor)||actor.startsWith('Build_ConveyorAttachment'))){
   for(const stack of val(obj,'mInventoryStacks',[])){
    add(leaf(stack.properties?.Item?.value?.itemReference?.pathName),bins.has(actor)?'sorted':'buffers',stack.properties.NumItems?.value||0);
   }
  }
  const chain=obj.specialProperties;
  if(chain?.beltsInChain && chain.items?.length && inside.has(leaf(chain.lastBelt.pathName))){
   for(const part of chain.items)add(leaf(part.item.itemReference.pathName),'belts',1);
  }
 }
 return {file:path.basename(file),saved:fs.statSync(file).mtime.toISOString(),items};
}
assert(process.argv.length>2,'Supply one or more matching autosave paths');
console.log(JSON.stringify(process.argv.slice(2).map(snapshot),null,2));
