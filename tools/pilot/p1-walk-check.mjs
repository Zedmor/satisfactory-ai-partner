// Reconcile each installed part with a build receipt, the issued kit and a later autosave.
import * as K from '../planner/bp-kit.mjs';
import {parseSave,cls,leaf,placedInstance} from '../planner/savelib.mjs';
import fs from 'node:fs';
import {basename} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const n3=process.argv.includes('--n3');
const gallery=n3&&process.argv.includes("--gallery");
const root=new URL(n3?'../planner/runs/n3/':'../planner/runs/p1/',import.meta.url);
const read=k=>JSON.parse(fs.readFileSync(new URL('commission/'+k+'.json',root)));
const file=process.argv[2],digest=()=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const hash=digest(),s=parseSave(file);
assert.equal(s.header.sessionName,'test');
const lw=s.objs.find(o=>cls(o)==='FGLightweightBuildableSubsystem').specialProperties.buildables;
const checks=[],total={};
for(const part of gallery?['South','West','gallery']:n3?['South','West']:['east','sw']){
 if(!n3&&!fs.existsSync(new URL('commission/'+part+'-placed.json',root)))continue;
 const m=read(part==='gallery'?'gallery':n3?'viaduct-'+part:part+'-kit');
 const r=read(part==='gallery'?'gallery-placed':n3?'placed-'+m.name:part+'-placed');
 assert(fs.statSync(file).mtimeMs>r.time*1000,'Wait for a later save');
 const proxy=s.objs.find(o=>leaf(o.instanceName)===r.proxy);
 assert(proxy,'Missing '+r.proxy);
 assert.deepEqual(r.charged,m.cost);
 assert.equal(r.stamp,m.name);
 assert.equal(proxy.properties.mBlueprintName.value.value,m.name);
 for(const [k,n]of Object.entries(m.cost))total[k]=(total[k]||0)+n;
 const src=new URL(n3?m.bp:"commission/"+m.name,root).pathname;
 const bp=K.loadBlueprint(src+'.sbp',src+'.sbpcfg');
 assert.deepEqual(K.checkReferences(bp.objects).errors,[]);
 if(n3)assert.deepEqual(Object.fromEntries(bp.header.itemCosts.map(([k,v])=>[K.short(k.pathName),v])),r.charged);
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
 }
 checks.push({part,proxy:r.proxy,count:expected.length,maxErrorCm:maxError});
}

assert(checks.length>0);
if(n3)assert.deepEqual(checks.map(q=>q.count),gallery?[322,419,69]:[322,419]);
assert.equal(digest(),hash);
const report={checks,total,save:basename(file),sha256:hash};
fs.writeFileSync(new URL(gallery?'commission/gallery-check.json':'commission/walk-check.json',root),JSON.stringify(report,null,1)+'\n');
console.log(report);
