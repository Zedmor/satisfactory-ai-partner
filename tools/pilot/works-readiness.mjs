// Offline reconciliation with the exact construction issue. No save writes.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {parseSave,leaf,cls,val,loadGameData} from '../planner/savelib.mjs';

const file=process.argv[2];
assert(file,'Pass a saved game path');
const c=parseSave(file);
const read=path=>JSON.parse(fs.readFileSync(new URL('../planner/runs/'+path,import.meta.url)));
const w=read('hm1-live/warehouse.json');
assert(c.header.sessionName===w.session && w.session==='test');
const cost=read('l2-live/issued.json')['HUB-P1-Works'].cost;
const gd=loadGameData().gameData;
const totals=new Map();
for(const o of c.objs){
 if(cls(o)!=='FGInventoryComponent'||!/\.(Inventory|StorageInventory|OutputInventory)$/.test(o.instanceName))continue;
 const key=o.instanceName.split('.').at(-2),t=totals.get(key)??{};
 for(const stack of val(o,'mInventoryStacks',[])){
 const id=leaf(stack.properties?.Item?.value?.itemReference?.pathName);
 if(id)t[id]=(t[id]??0)+(stack.properties.NumItems?.value||0);
 }
 totals.set(key,t);
}
const players=[...totals.keys()].filter(v=>v.startsWith('Char_Player_C_'));
assert.equal(players.length,1,'Verify the correct Pioneer');
const [id]=players;
for(const line of w.lines)for(const bin of line.bins)assert(totals.has(bin),'Unknown warehouse bin '+bin);
let rows=[];
for(const [key,n]of Object.entries(cost)){
 const l=w.lines.find(r=>r.item===key)??{bins:[],reserve:0,stack:null};
 const bag=totals.get(id)[key]??0;
 const stock=l.bins.reduce((a,b)=>a+(totals.get(b)[key]??0),0);
 const source=totals.get(l.source)?.[key]??0;
 const inTransit=[w.departure,w.arrival].reduce((a,b)=>a+(totals.get(b)[key]??0),0);
 const name=Object.values(gd.items).find(o=>o.className===key).displayName;
 rows.push({name,required:n,carried:bag,warehouse:stock,transit:inTransit,source,reserve:l.reserve,missing:Math.max(0,n-bag-stock),stack:l.stack});
}

console.log(JSON.stringify({session:w.session,lastSaved:fs.statSync(file).mtime.toISOString(),rows},null,2));
