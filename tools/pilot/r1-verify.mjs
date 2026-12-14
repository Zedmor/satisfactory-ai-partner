// Cross-check actual R1 native stamps against seven surveyed, powered Manufacturers.
import {fileURLToPath} from 'node:url';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import assert from 'node:assert/strict';
import * as K from '../planner/bp-kit.mjs';
const cwd=fileURLToPath(new URL('../planner/',import.meta.url));
const root=path.join(cwd,'runs/r1'), packageDir=path.join(root,'production/F-R1'), bp=path.join(packageDir,'bp');
const read=p=>JSON.parse(fs.readFileSync(p));
const sample=read(path.join(root,'survey/machines.json'));
assert.equal(new Set(sample.map(m=>m.id)).size,7);
const layout=read(path.join(packageDir,'layout.json'));
const manifest=read(path.join(bp,'manifest.json'));
const checks=read(path.join(bp,'tile-bp-summary.json'));
assert(read(path.join(root,'base-summary.json')).pass);
assert(checks.verify.assembledOk && checks.verify.tilesOk===16 && !checks.blocking.count);
assert.equal(checks.couplings.matched,24);
const cost={},pivots=[],schedule=[];
for(const t of manifest.tiles){
 const b=K.loadBlueprint(path.join(bp,t.files.sbp),path.join(bp,t.files.sbpcfg));
 assert.deepEqual(K.checkReferences(b.objects).errors,[]);
 assert(b.header.itemCosts.length);
 const xyz=[688+t.originBuiltM[0],-560-t.originBuiltM[1],140+t.originBuiltM[2]];
 const local={};
 for(const [ref,n] of b.header.itemCosts){
  assert(Number.isInteger(n) && n>0);
  const item=K.short(ref.pathName);
  cost[item]=(cost[item]||0)+n;
  local[item]=(local[item]||0)+n;
 }
 schedule.push({id:t.id,file:t.files.sbp,xyz,size:t.sizeM,cost:local});
 for(const o of b.objects.filter(v=>K.short(v.typePath)==='Build_ManufacturerMk1_C')){
  const rec=K.short(o.properties.mCurrentRecipe.value.pathName);
  const machine=layout.floors[0].machines.find(m=>m.recipe===rec);
  const world=K.tr(o).map((x,k)=>x/100+xyz[k]);
  assert.deepEqual(world,[688+machine.x,-608+machine.y,140]);
  assert(Math.abs(o.transform.rotation.z)<1e-5);
  assert(Math.abs((o.properties.mCurrentPotential?.value??1)-machine.clock)<1e-5);
  const ports={};
  for(const k of ['Input0','Input1','Input2','Input3','Output0']){
   const port=b.objects.find(v=>v.instanceName===o.instanceName+'.'+k);
   const to=port.properties.mConnectedComponent?.value.pathName;
   if(k==='Input3'){assert(!to);continue}
   const lift=b.objects.find(v=>v.instanceName===to?.slice(0,to.lastIndexOf('.')));
   assert(lift && K.short(lift.typePath).startsWith('Build_ConveyorLift'));
   const delta=K.sub(K.tr(lift),K.tr(o));
   for(const m of sample){
    // FRM uses a bearing 90 degrees above Unreal yaw. Rotate the measured offset back to local XY.
    const [u,v,z]=m.local_cm[k], x=-v||0,y=u;
    assert.equal(delta[0],x);
    const gap=(delta[1]-y)*(k.startsWith('Input')?-1:1);
    assert.equal(z,100);
    assert(gap>=100 && gap<=300);
    ports[k]={faceCm:[x,y,z],standOffCm:gap};
   }
  }
  pivots.push({machine:machine.tag,rec,world,ports});
 }
}
assert.equal(pivots.length,2);
assert.equal(new Set(schedule.map(t=>t.file)).size,10);
if(process.argv.includes('--negative-tests')){
 const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'r1-test-'));
 try{
  for(const mode of ['missing-lift','wrong-recipe']){
   const bad=structuredClone(layout),t=bad.tiles.find(t=>t.id==='L1-A2');
   if(mode==='missing-lift'){
    const i=t.lifts.findIndex(v=>v.machine==='MN-101' && v.dir==='down' && v.port===2);
    assert(i>=0);t.lifts.splice(i,1);
   }else t.machines[0].io.in.pop();
   const input=path.join(tmp,'layout.json');
   fs.writeFileSync(input,JSON.stringify(bad));
   const r=spawnSync('node',['tile-bp.mjs',input,tmp],{cwd,encoding:'utf8',maxBuffer:16e6});
   if(mode==='wrong-recipe'){assert(r.status!==0 && r.stderr.includes('Manufacturer inputs disagree'));continue}
   const s=read(path.join(tmp,'tile-bp-summary.json'));
   assert(s.layoutProblems.some(v=>v.code==='dangling' && v.example.includes('Input2')),JSON.stringify(s.layoutProblems).slice(0,900));
   const gate=spawnSync('.venv/bin/python',['-c','import json,verify,sys;assert not verify.g4(json.load(open(sys.argv[1])))["pass"]',path.join(tmp,'tile-bp-summary.json')],{cwd});
   assert.equal(gate.status,0,gate.stderr.toString());
  }
 }finally{fs.rmSync(tmp,{recursive:true,force:true})}
}
fs.writeFileSync(path.join(root,'survey/stamps.json'),JSON.stringify({cost,pivots,schedule},null,1)+'\n');
console.log(pivots.map(v=>v.world),cost);
