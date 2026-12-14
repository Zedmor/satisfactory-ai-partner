import {audit} from './conveyor-audit.mjs';
import assert from 'node:assert/strict';

const first = 'Build_ConveyorBeltMk3_C_1', second='Build_ConveyorBeltMk1_C_2';
const splitter='Build_ConveyorAttachmentSplitter_C_3';
const machine='Build_AssemblerMk1_C_4';
const units=[{ID:machine,IsConfigured:true,Recipe:'Stator',ingredients:[{ClassName:'Pipe'}]}];
const link=(source,out,dest,input)=>({instanceName:'Level.'+source+'.'+out,properties:{
  mConnectedComponent:{value:{pathName:'Level.'+dest+'.'+input}}}});
const chain={instanceName:'Level.Chain',specialProperties:{beltsInChain:[],lastBelt:{pathName:'Level.'+first},
  items:['Ore','Pipe','Ore'].map((k,i)=>({item:{itemReference:{pathName:'Desc.'+k}},position:10-i}))}};
const edges=[link(first,'ConveyorAny1',splitter,'Input1'),link(splitter,'Output1',second,'ConveyorAny0'),link(second,'ConveyorAny1',machine,'Input1')];
const read=(links)=>audit({objs:[chain,...links]},units);
assert.equal(read(edges).wrong,2);
assert.equal(read(edges).conflicts[0].head,'Ore');
assert.equal(read([...edges,link(splitter,'Output2','Build_StorageContainerMk1_C_9','Input1')]).checked,0);
assert.equal(read([...edges,link(splitter,'Output2',first,'ConveyorAny0')]).checked,0);
assert.equal(read([link(first,'ConveyorAny1','Build_ConveyorAttachmentSplitterSmart_C_7','Input1')]).checked,0);
units[0].ingredients.push({ClassName:'Ore'});
assert.equal(read(edges).wrong,0);
console.log('Conveyor audit accepts valid feeds and skips ambiguous, smart and cyclic routes.');
