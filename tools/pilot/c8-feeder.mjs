// Read-only field check of C8's two existing conductors and the reserved pad.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import fs from 'node:fs';
import {parseSave,loadGameData,leaf,cls,val,owner,posM,placedInstance} from '../planner/savelib.mjs';

const file=process.argv[2];
const hash=()=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const sha=hash();
const w=parseSave(file);
assert.equal(w.header.sessionName,'test');
const one=rows=>{assert.equal(rows.length,1);return rows[0]};
const load=key=>JSON.parse(fs.readFileSync(new URL('../planner/runs/c8-accelerator/commission/'+key+'.json',import.meta.url)));
const grid=one(w.objs.filter(o=>cls(o)==='FGPowerCircuit'&&val(o,'mCircuitID')===3));
const sockets=new Set(val(grid,'mComponents').map(p=>p.pathName));
const batteries=[...sockets].filter(p=>leaf(owner(p)).startsWith('Build_PowerStorageMk1_C_'));
const storage=posM(w.byName.get(owner(one(batteries))));
const conductors=[];
for(const [name,degree] of [['power',[4,2]],['branch',[2,1]]]){
 const invoice=load(name);
 const wire=one(w.objs.filter(o=>cls(o)==='Build_PowerLine_C'&&
   leaf(owner(o.specialProperties.source.pathName))===invoice.src&&
   leaf(owner(o.specialProperties.target.pathName))===invoice.dst));
 const points=one(val(wire,'mWireInstances')).properties.Locations;
 assert.equal(points.length,2);
 const ends=['source','target'].map((k,i)=>{
  const port=wire.specialProperties[k].pathName;
  assert(sockets.has(port),'Wrong circuit');
  const wires=val(w.byName.get(port),'mWires');
  assert.equal(wires.length,degree[i]);
  one(wires.filter(ref=>ref.pathName===wire.instanceName));
  return [...'xyz'].map(a=>{
   const cm=points[i].value[a];
   assert(Math.abs(cm-invoice.sockets[i][a])<1,'Cable endpoint shifted');
   return cm/100;
  });
 });
 conductors.push({name,ends,degree});
}
const deck=load('placed-Deck');
assert.deepEqual(deck.charged,load('Deck').cost);
const types=one(w.objs.filter(o=>cls(o)==='FGLightweightBuildableSubsystem')).specialProperties.buildables;
const tiles=one(types.filter(t=>leaf(t.typeReference.pathName)==='Build_Foundation_Concrete_8x1_C')).instances
 .filter(o=>placedInstance(o)&&leaf(o.blueprintProxy?.pathName)===deck.proxy).map(posM);
assert.equal(tiles.length,45);
for(const y of [132,140,148,156,164])one(tiles.filter(t=>t[0]===1448&&t[1]===y&&t[2]===175.5));
const actors=w.objs.filter(o=>o.transform&&cls(o).startsWith('Build_')).filter(o=>{
 const [x,y,z]=posM(o);
 return x>=1444&&x<=1452&&y>=128&&y<=152&&z>=176;
});
assert.equal(actors.length,0,'Survey new equipment anchors before assigning the pad');
const {items,buildings}=loadGameData().gameData;
const estimate={};
for(const part of ['Build_PowerSwitch_C','Build_PowerStorageMk1_C']){
 const materials=buildings[part].buildCost;
 assert(materials.length);
 for(const line of materials){
  const name=items[line.itemClassName].displayName;
  estimate[name]=(estimate[name]||0)+line.amount;
 }
}
assert.equal(hash(),sha);
console.log(JSON.stringify({sha,play:w.header.playDurationSeconds,tiles,storage,conductors,estimate}));
