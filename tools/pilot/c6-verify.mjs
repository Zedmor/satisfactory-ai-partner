// Reconcile each installed part with a build receipt, the issued kit and a later autosave.
import * as K from '../planner/bp-kit.mjs';
import {parseSave,cls,leaf,placedInstance} from '../planner/savelib.mjs';
import fs from 'node:fs';
import {basename} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const root=new URL('../planner/runs/c6-powder/',import.meta.url);
const read=k=>JSON.parse(fs.readFileSync(new URL('commission/'+k+'.json',root)));
const file=process.argv[2],digest=()=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const hash=digest(),s=parseSave(file);
assert.equal(s.header.sessionName,'test');
const lw=s.objs.find(o=>cls(o)==='FGLightweightBuildableSubsystem').specialProperties.buildables;
const checks=[],total={};
for(const part of ['works','feed']){
 const r=read('placed-'+part),m=read(part.toLowerCase());
 assert(K.len(K.sub([r.pose.x,r.pose.y,r.pose.z],K.mul(m.origin,100)))<.01);
 m.origin=m.modelOrigin;
 m.yaw??=0;
 const proxy=s.objs.find(o=>leaf(o.instanceName)===r.proxy);
 assert(proxy,'Missing '+r.proxy);
 assert.deepEqual(r.charged,m.cost);
 assert.equal(r.stamp,m.name);
 assert.equal(proxy.properties.mBlueprintName.value.value,m.name);
 for(const [k,n]of Object.entries(m.cost))total[k]=(total[k]||0)+n;
 const src=new URL(m.bp,root).pathname;
 const bp=K.loadBlueprint(src+'.sbp',src+'.sbpcfg');
 assert.deepEqual(K.checkReferences(bp.objects).errors,[]);
 assert.deepEqual(Object.fromEntries(bp.header.itemCosts.map(([k,n])=>[K.short(k.pathName),n])),m.cost);
 const expected=bp.objects.filter(e=>e.transform);
 const rows=[];
 for(const t of lw)for(const i of t.instances)
   if(placedInstance(i)&&leaf(i.blueprintProxy?.pathName)===r.proxy)rows.push({c:leaf(t.typeReference.pathName),i});
 for(const o of s.objs)if(o.transform&&leaf(o.properties?.mBlueprintProxy?.value?.pathName)===r.proxy)rows.push({c:cls(o),i:o});
 console.log(part,expected.length,rows.length);
 assert.equal(rows.length,expected.length);
 const bind=new Map();
 let maxError=0;
 for(const o of expected){
  const p=K.add(K.mul(m.origin,100),K.qrot(K.quatYaw(m.yaw),K.tr(o)));
  const c=K.short(o.typePath),axis=v=>K.qrot(K.quatYaw(m.yaw),K.qrot(o.transform.rotation,v));
  // The game bakes yaw into the spline control points and resets actor rotation.
  const sameOrientation=i=>{
   const match=(a,b)=>K.len(K.sub(axis(a),K.qrot(i.transform.rotation,b)))<.01;
   const points=o.properties.mSplineData?.values;
   if(!points)return [[1,0,0],[0,1,0]].every(v=>match(v,v));
   const saved=i.properties.mSplineData.values;
   const vector=v=>[v.x,v.y,v.z];
   return saved.length===points.length&&points.every((u,n)=>
    ['Location','ArriveTangent','LeaveTangent'].every(k=>
     match(vector(u.properties[k].value),vector(saved[n].properties[k].value))));
  };
  const idx=rows.findIndex(q=>q.c===c && K.len(K.sub(p,K.tr(q.i)))<1 && sameOrientation(q.i));
  assert(idx>=0,'Check pose '+c+' '+p);
  const {i}=rows.splice(idx,1)[0];
  if(i.instanceName)bind.set(o.instanceName,i.instanceName);
  maxError=Math.max(maxError,K.len(K.sub(p,K.tr(i))));
  if(c==='Build_Beam_C') assert(Math.abs(i.instanceSpecificData.properties.BeamLength.value-o.properties.mLength.value)<.01);
  if(o.properties.mCurrentRecipe){
   assert.equal(i.properties.mCurrentRecipe?.value.pathName,o.properties.mCurrentRecipe.value.pathName);
   assert(Math.abs((i.properties.mPendingPotential?.value??1)-(o.properties.mPendingPotential?.value??1))<.0001);
  }
 }
 let ports=0,wires=0;
 function resolve(ref){
   const split=ref.lastIndexOf('.');
   const parent=bind.get(ref.slice(0,split));assert(parent);
   return parent+ref.slice(split);
 }
 for(const e of bp.objects){
   if(e.properties.mConnectedComponent?.value?.pathName){
     const actual=s.byName.get(resolve(e.instanceName));
     assert.equal(actual.properties.mConnectedComponent.value.pathName,resolve(e.properties.mConnectedComponent.value.pathName));
     ports++;
   }
   if(K.short(e.typePath)==='Build_PowerLine_C'){
     const saved=s.byName.get(bind.get(e.instanceName));
     for(const k of ['source','target'])assert.equal(saved.specialProperties[k].pathName,resolve(e.specialProperties[k].pathName));
     wires++;
   }
 }
 assert.equal(ports,part==='works'?198:20);
 checks.push({name:m.name,ports,wires,proxy:r.proxy,count:expected.length,maxErrorCm:maxError});
}
const actor=new Map(s.objs.map(o=>[leaf(o.instanceName),o]));
const mine=read("mine");
assert.equal(leaf(actor.get(mine.result.actor).properties.mExtractableResource.value.pathName),"BP_ResourceNode514");
for(const [k,n] of Object.entries(mine.cost))total[k]=(total[k]||0)+n;
const chain=s.objs.find(o=>leaf(o.instanceName)==='FGConveyorChainActor_RepSizeMedium_2147204294').specialProperties;
const belts=chain.beltsInChain.map(e=>leaf(e.beltRef.pathName));
assert.equal(belts.length,11);
assert(Math.abs(chain.totalLength/100-read('feed').length)<.1);
if(belts[0]!=='Build_ConveyorBeltMk3_C_2147205790')belts.reverse();
const path=[mine.result.actor,...belts,'Build_StorageContainerMk2_C_2147230558'];
for(let i=0;i<path.length-1;i++){
 const a=actor.get(path[i]),b=actor.get(path[i+1]);
 const x=a.instanceName+'.'+(i===0?'Output0':'ConveyorAny1'),y=b.instanceName+'.'+(i===11?'Input0':'ConveyorAny0');
 for(const [u,v]of [[x,y],[y,x]])assert.equal(s.byName.get(u)?.properties.mConnectedComponent?.value.pathName,v);
}
const wires=[];
const wireRows=s.objs.filter(o=>cls(o)==='Build_PowerLine_C');
for(const key of ['mine','hall']){
 const w=read('feed-'+key);
 const ids=[w.src,w.dst].sort();
 const found=wireRows.filter(o=>['source','target'].map(k=>o.specialProperties[k].pathName.split('.').at(-2)).sort().join()===ids.join());
 assert.equal(found.length,1);
 total.Desc_Cable_C+=w.charged.Desc_Cable_C;
 wires.push({id:leaf(found[0].instanceName),...w});
}
assert.equal(digest(),hash);
const cn=actor.get('Build_ConstructorMk1_C_2147230559');
const fitted=leaf(cn.properties.mCurrentRecipe?.value.pathName||'');
assert(['','Recipe_CopperDust_C'].includes(fitted));
const supplement=process.argv.includes('--supplement');
const pending=cn.properties.mPendingPotential?.value??1;
assert(Math.abs(pending-(supplement?1:.80))<.0001,'Review CN-101 operating clock');
if(supplement){
 assert.equal(fitted,'Recipe_CopperDust_C');
 assert(Math.abs((cn.properties.mCurrentPotential?.value??1)-1)<.0001,'Wait for CN-101 to reach 100%');
}
assert.equal(checks.reduce((n,b)=>n+b.count,0)+wires.length+1,710);
const report={fitted,pending,source:basename(file),saved:fs.statSync(file).mtime.toISOString(),hash,checks,path,wires,total};
console.log(total,checks.map(q=>[q.count,q.ports,q.wires]));
fs.writeFileSync(new URL(supplement?'commission/c6-supplement.json':'commission/c6-asbuilt.json',root),JSON.stringify(report,null,1)+'\n');
