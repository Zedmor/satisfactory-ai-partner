// Reconcile each installed part with a build receipt, the issued kit and a later autosave.
import * as K from '../planner/bp-kit.mjs';
import {parseSave,cls,leaf,placedInstance} from '../planner/savelib.mjs';
import fs from 'node:fs';
import {basename} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const root=new URL('../planner/runs/c4/',import.meta.url);
const read=k=>JSON.parse(fs.readFileSync(new URL('commission/'+k+'.json',root)));
const file=process.argv[2],digest=()=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const hash=digest(),s=parseSave(file);
assert.equal(s.header.sessionName,'test');
const lw=s.objs.find(o=>cls(o)==='FGLightweightBuildableSubsystem').specialProperties.buildables;
const checks=[],total={};
for(const part of ['works','cliff']){
 const local=part==='works'?root:new URL('../p1/',root);
 const load=k=>JSON.parse(fs.readFileSync(new URL('commission/'+k+'.json',local)));
 const r=load(part==='works'?'placed':'cliff-placed'),m=load(part==='works'?'works':'cliff-kit');
 assert.deepEqual(r.pose,part==='works'?[608,-1112,106,0]:[1372,578,119,0]);
 const proxy=s.objs.find(o=>leaf(o.instanceName)===r.proxy);
 assert(proxy,'Missing '+r.proxy);
 assert.deepEqual(r.charged,m.cost);
 assert.equal(r.stamp,m.name);
 assert.equal(proxy.properties.mBlueprintName.value.value,m.name);
 if(part==="works")for(const [k,n]of Object.entries(m.cost))total[k]=(total[k]||0)+n;
 const src=new URL(m.bp,local).pathname;
 const bp=K.loadBlueprint(src+'.sbp',src+'.sbpcfg');
 assert.deepEqual(K.checkReferences(bp.objects).errors,[]);
 const expected=bp.objects.filter(e=>e.transform);
 const rows=[];
 for(const t of lw)for(const i of t.instances)
   if(placedInstance(i)&&leaf(i.blueprintProxy?.pathName)===r.proxy)rows.push({c:leaf(t.typeReference.pathName),i});
 for(const o of s.objs)if(o.transform&&leaf(o.properties?.mBlueprintProxy?.value?.pathName)===r.proxy)rows.push({c:cls(o),i:o});
 console.log(part,expected.length,rows.length);
 assert.equal(rows.length,expected.length);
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
  maxError=Math.max(maxError,K.len(K.sub(p,K.tr(i))));
  if(c==='Build_Beam_C') assert(Math.abs(i.instanceSpecificData.properties.BeamLength.value-o.properties.mLength.value)<.01);
  if(o.properties.mCurrentRecipe){
   assert.equal(i.properties.mCurrentRecipe?.value.pathName,o.properties.mCurrentRecipe.value.pathName);
   assert(Math.abs((i.properties.mPendingPotential?.value??1)-(o.properties.mPendingPotential?.value??1))<.0001);
  }
 }
 checks.push({name:m.name,proxy:r.proxy,count:expected.length,maxErrorCm:maxError});
}
const wires=[];
const wireRows=s.objs.filter(o=>cls(o)==='Build_PowerLine_C');
{
 const w=read('wire');
 const ids=[w.src,w.dst].sort();
 const found=wireRows.filter(o=>['source','target'].map(k=>o.specialProperties[k].pathName.split('.').at(-2)).sort().join()===ids.join());
 assert.equal(found.length,1);
 total.Desc_Cable_C+=w.charged.Desc_Cable_C;
 wires.push({id:leaf(found[0].instanceName),...w});
}
assert.equal(checks[0].count,250);
assert.equal(checks[1].count,44);
assert.equal(digest(),hash);
const report={source:basename(file),saved:fs.statSync(file).mtime.toISOString(),hash,checks,wires,total};
console.log(checks,total);
fs.writeFileSync(new URL('commission/c4-asbuilt.json',root),JSON.stringify(report,null,1)+'\n');
