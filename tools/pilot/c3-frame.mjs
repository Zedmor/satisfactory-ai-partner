// C3 steelwork, linked to the measured footings in the site dossier.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/c3/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(folder+k+'.json'));
const ground=read('commission/posts');
const {probes,hits}=read('commission/hall188');
assert(probes.length===600&&probes.every(p=>!p.hit&&p.z===194)&&!hits.length);
assert.deepEqual(read('project').packages[0].footprint,{x0:1296,x1:1536,y0:-32,y1:8,z:188});
const origin=[1416,-12,140],name='HUB-P1-C3-Frame';
const {base,lib,objects,pads,members,small,add,steel}=conveyorKit(folder,origin,origin,0,1983500000);
const xx=Array.from({length:15},(_,i)=>i*16+1300).concat(1532);
for(const x of xx) {
 for(const y of [-28,4]) {
  const q=ground.find(p=>p.x===x&&p.y===y);
  assert(q.resolved&&q.kind.startsWith('Landscape')&&q.z>14300&&q.z<16600);
  const center=[x,y,Math.floor(q.z/100)-1], ankle=center[2]+2;
  assert(ankle>q.z/100&&ankle<170);
  add(small,center);pads.push({center,small:true,ground:q.z/100});
  steel([x,y,ankle],[x,y,186.7],'column');
  const side=y===4?-1:1;
  steel([x,y,180],[x,y+6*side,186.7],'knee');
  if(x<1532)steel([x,y,180],[x+5, y,186],'knee');
  if(x>1300)steel([x,y,180],[x-5, y,186],'knee');
  if((x-1300)%48===0 && x<1524) {
   const next=ground.find(p=>p.x===x+16&&p.y===y);
   steel([x,y,ankle],[x+16,y,179],'brace');
   steel([x+16,y,Math.floor(next.z/100)+1],[x,y,179],'brace');
  }
 }
 steel([x,-32,186.7],[x,8,186.7],'crosshead');
}
for(const y of [-28,-12,4])steel([1296,y,186],[1536,y,186],'girder');
assert.equal(pads.length,32);
const bp=K.makeBlueprint(base,name,objects,[30,5,12],'C3 · 32 surveyed piers, paired braces and girders. +188 m finished floor.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const path='production/F-C3/issue/';
fs.mkdirSync(folder+path,{recursive:true});
const w=K.writeBlueprint(bp,folder+path,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const entities=copy.objects.filter(o=>o.transform).length;
console.log(name,entities,cost);
fs.writeFileSync(folder+'commission/frame.json',JSON.stringify({name,bp:path+name,origin,entities,pads,members,cost},null,1)+'\n');
