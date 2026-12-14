// Keep the original paid sorter stamp intact. Include the four commissioned
// field filters only when their HM-1 issue file is present.
import {readFileSync,existsSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';

export function filters(folder) {
  const base=JSON.parse(readFileSync(join(folder,'sorters.json')));
  assert.equal(base.length,42);
  const file=join(folder,'tier8-inlets.json');
  if(!existsSync(file))return base;
  const extra=JSON.parse(readFileSync(file));
  const expected=[
    ['2B02','Supercomputer',-813.5,7404,7420],
    ['2B03','Heavy Modular Frame',-831.5,7408,7422]
  ].flatMap(([bay,item,y,g,b])=>['A','B'].map((suffix,i)=>({
    bay:'ST-'+bay+suffix,item,x:1029.5,y:y-6*i,z:165,
    inlet:'Build_ConveyorAttachmentSplitterSmart_C_214726'+(g-i),
    bin:'Build_StorageContainerMk2_C_214726'+(b-i)
  })));
  assert.deepEqual(extra,expected);
  const all=base.concat(extra);
  assert.equal(new Set(all.map(v=>v.bay)).size,46);
  assert.equal(new Set(all.map(v=>[v.x,v.y,v.z].join())).size,46);
  // The original field gates were set to coal but never received rail stock.
  if(existsSync(join(folder,'screw-inlets.json'))){
    const patch=JSON.parse(readFileSync(join(folder,'screw-inlets.json')));
    assert.deepEqual(patch,['A','B'].map((letter,i)=>({
      bay:'ST-1A05'+letter,item:'Screws',x:994.5,y:-871.5-6*i,z:153,
      inlet:'Build_ConveyorAttachmentSplitterSmart_C_214726'+(7544-i),
      bin:'Build_StorageContainerMk2_C_214726'+(7556-i)
    })));
    for(const e of patch)Object.assign(all.find(v=>v.bay===e.bay),e);
  }
  return all;
}
