// Enclose the closed south shelf and turn. The two short ends remain open.
import * as K from '../planner/bp-kit.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/n3/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(root+'commission/'+k+'.json'));
const {cells,deck,head}=read('gallery-scan');
assert.equal(cells.length,23);
assert(deck.length===92&&deck.every(t=>t.hit&&t.kind==='AbstractInstanceManager'));
assert(head.length===92&&head.every(t=>t.hit===false));
const prior=read('walk-check');
assert.deepEqual(prior.checks.map(c=>c.count),[322,419]);
const origin=[1280,820,149],name='HUB-P1-N3-Gallery',yaw=0;
const {base,lib,objects,add}=conveyorKit(root,origin,origin,0,1985105000);
const slab=lib.get('Build_Foundation_Concrete_8x1_C',['10412','11103','10013']);
const source=root+'production/F-N3/bp/F-N3-Mk2-ASSEMBLED';
const full=K.loadBlueprint(source+'.sbp',source+'.sbpcfg');
const cls='Build_Wall_Concrete_8x4_C';
const entity=full.objects.find(o=>K.short(o.typePath)===cls);
const wall={entity,cls,comps:full.objects.filter(o=>o.parentEntityName===entity.instanceName)};
const sides=['South','West'].flatMap(k=>read('viaduct-'+k).sides);
const walls=[];
for(const [x,y] of cells){
 add(slab,[x,y,153.5]);
 for(const [a,b,angle] of [[4,0,0],[-4,0,180],[0,4,90],[0,-4,-90]]){
  if(!sides.some(([u,v])=>u===x+a&&v===y+b))continue;
  const loc=[x+a,y+b,149];
  add(wall,loc,K.quatYaw(angle));
  walls.push({loc,angle});
 }
}
assert.equal(walls.length,46);
const bp=K.makeBlueprint(base,name,objects,[8,16,2],'N3 / Closed shelf gallery. Over existing parapets at +149 m. Inspect before opening.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const path='production/F-N3/issue/';
const w=K.writeBlueprint(bp,root+path,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
const roots=copy.objects.filter(o=>o.transform).map(o=>({kind:K.short(o.typePath),xyz:K.add(origin,K.mul(K.tr(o),.01))}));
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
assert.deepEqual(cost,{Desc_Cement_C:207});
fs.writeFileSync(root+'commission/gallery.json',JSON.stringify({name,bp:path+name,origin,yaw,roots,cost,walls,cells},null,1)+'\n');
console.log(name,roots.length,cost);
