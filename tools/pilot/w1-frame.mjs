// W1 steelwork, linked to the measured footings in the site dossier.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/w1/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(folder+k+'.json'));
const ground=read('commission/footings');
const {probes,hits}=read('commission/clearance-loaded');
assert(probes.length===671&&!hits.length);
assert.deepEqual(read('project').packages[0].footprint,{x0:1544,x1:1584,y0:-104,y1:136,z:168});
const origin=[1564,16,144],name='HUB-P1-W1-Frame';
const {base,lib,objects,pads,members,small,add,steel}=conveyorKit(folder,origin,origin,0,1982200000);
const yy=Array.from({length:15},(_,i)=>i*16-100).concat(132);
for(const y of yy) {
 for (const x of [1548,1580]) {
  const q=ground.find(p=>p.x===x&&p.y===y);
  assert(q.kind.startsWith('Landscape')&&q.high-q.low<.06&&!q.empty);
  const center=[x,y,Math.floor(q.low)-1],ankle=center[2]+2;
  assert(ankle>q.low&&ankle<164);
  add(small,center);pads.push({center,small:true,ground:q.low});
  steel([x,y,ankle],[x,y,166.7],'column');
  const side=x<1564?1:-1;
  steel([x,y,Math.max(ankle,161)],[x+6*side,y,166.7],'knee');
  if(ankle<159) {
   steel([x,y,161],[x-3.5*side,y,166.7],'knee');
   if(y<124)steel([x,y,ankle],[x,y+7,166],'brace');
   if(y>-100&&y<132)steel([x,y,ankle],[x,y-7,166],'brace');
  }
 }
 steel([1544,y,166.7],[1584,y,166.7],'crosshead');
}
for(const x of [1548,1564,1580])steel([x,-104,166],[x,136,166],'girder');
const bp=K.makeBlueprint(base,name,objects,[5,30,6],'W1 · 32 surveyed piers, portal frames and girders. +168 m finished floor.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const path='production/F-W1/issue/';
fs.mkdirSync(folder+path,{recursive:true});
const w=K.writeBlueprint(bp,folder+path,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const entities=copy.objects.filter(o=>o.transform).length;
console.log(name,entities,cost);
fs.writeFileSync(folder+'commission/frame.json',JSON.stringify({name,bp:path+name,origin,entities,pads,members,cost},null,1)+'\n');
