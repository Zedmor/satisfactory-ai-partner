import assert from 'node:assert/strict';
import {TemplateLib, short} from './bp-kit.mjs';
import {loadGameData, ROOT} from './savelib.mjs';
import {pieceCost, stampCost} from './blueprint-cost.mjs';

const library = new TemplateLib(ROOT+'/downloads', ['11423', '11488', '10013']);
const buildings = loadGameData().gameData.buildings;
for (const [id,count,sheets] of [['11423',6,44],['11488',18,259]]) {
  const bp=library.bps[id];
  const tubes=bp.objects.filter(o=>short(o.typePath)==='Build_PipeHyper_C');
  assert.equal(tubes.length,count);
  assert.equal(tubes.reduce((s,o)=>s+pieceCost(o,short(o.typePath)).multiplier,0),sheets);
  // Reconcile against the native cost including other uses of these parts.
  const items=['Desc_CopperSheet_C','Desc_SteelPipe_C'];
  const objects=bp.objects.filter(o=>{
    const k=short(o.typePath);
    return k==='Build_PipeHyperStart_C'||buildings[k]?.buildCost?.some(t=>items.includes(t.itemClassName));
  });
  const cost=Object.fromEntries(stampCost(objects,buildings,library).map(([r,v])=>[short(r.pathName),v]));
  for (const key of items) assert.equal(cost[key],bp.header.itemCosts.find(([r])=>short(r.pathName)===key)[1],id+' '+key);
}
assert.throws(()=>pieceCost({},'Build_PipeHyper_C'),/Missing Hypertube geometry/);
console.log('Native tube material totals match in both mixed blueprints');
