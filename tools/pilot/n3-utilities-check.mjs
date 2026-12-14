// Reconcile each installed part with a build receipt, the issued kit and a later autosave.
import * as K from '../planner/bp-kit.mjs';
import {parseSave,cls,leaf,val,owner,placedInstance} from '../planner/savelib.mjs';
import fs from 'node:fs';
import {basename} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const root=new URL('../planner/runs/n3/',import.meta.url);
const read=k=>JSON.parse(fs.readFileSync(new URL('commission/'+k+'.json',root)));
const file=process.argv[2],digest=()=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const hash=digest(),s=parseSave(file);
assert.equal(s.header.sessionName,'test');
const lw=s.objs.find(o=>cls(o)==='FGLightweightBuildableSubsystem').specialProperties.buildables;
const checks=[],total={};
{
 const r=read('gas-placed'),m=read('gas-kit');
 const proxy=s.objs.find(o=>leaf(o.instanceName)===r.proxy);
 assert(proxy,'Missing '+r.proxy);
 assert.deepEqual(r.charged,m.cost);
 assert.equal(r.stamp,m.name);
 assert.equal(proxy.properties.mBlueprintName.value.value,m.name);
 for(const [k,n]of Object.entries(m.cost))total[k]=(total[k]||0)+n;
 const src=new URL(m.bp,root).pathname;
 const bp=K.loadBlueprint(src+'.sbp',src+'.sbpcfg');
 assert.deepEqual(K.checkReferences(bp.objects).errors,[]);
 const expected=bp.objects.filter(e=>e.transform);
 const rows=[];
 for(const t of lw)for(const i of t.instances)
   if(placedInstance(i)&&leaf(i.blueprintProxy?.pathName)===r.proxy)rows.push({c:leaf(t.typeReference.pathName),i});
 for(const o of s.objs)if(o.transform&&leaf(o.properties?.mBlueprintProxy?.value?.pathName)===r.proxy)rows.push({c:cls(o),i:o});
 console.log(m.name,expected.length,rows.length);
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
const wires=[],nodes=new Map(s.objs.filter(o=>o.transform).map(o=>[leaf(o.instanceName),o]));
const charge=r=>{for(const [k,n]of Object.entries(r.charged))total[k]=(total[k]||0)+n};
for(const key of ['post-feed','lo-feed','hi-feed']){
 const r=read('n3-'+key);
 const found=s.objs.filter(o=>cls(o)==='Build_PowerLine_C'&&
  ['source','target'].map(k=>o.specialProperties[k].pathName.split('.').at(-2)).sort().join()===[r.src,r.dst].sort().join());
 assert.equal(found.length,1);
 wires.push(leaf(found[0].instanceName));charge(r);
}
for(const key of ['switchpost','lower-lift','upper-lift']){
 const r=read('n3-'+key),o=nodes.get(r.result.actor);
 assert.equal(r.result.state,'built');
 assert(o&&K.len(K.sub(K.tr(o),['x','y','z'].map(k=>r.result.position_cm[k])))<1);
 charge(r);
}
for(const key of ['gas-intake','gas-outlet','water-link']){
 const r=read('n3-'+key);
 assert.equal(cls(nodes.get(r.line.name)),'Build_Pipeline_C');
 charge(r);
}
const nets=new Map();
for(const o of s.objs.filter(o=>cls(o)==='FGPipeNetwork')){
 const type=leaf(val(o,'mFluidDescriptor')?.pathName);
 for(const ref of val(o,'mFluidIntegrantScriptInterfaces',[])||[]){
  if(ref.pathName)nets.set([type,leaf(/\.Build_[^.]*$/.test(ref.pathName)?ref.pathName:owner(ref.pathName))].join(),o.instanceName);
 }
}
const edges=new Map();
for(const o of s.objs){
 const t=val(o,'mConnectedComponent')?.pathName;
 if(!t||!o.instanceName.includes('Build_'))continue;
 const k=owner(o.instanceName);
 if(!edges.has(k))edges.set(k,[]);
 edges.get(k).push([o.instanceName,t]);
}
function trace(type,start,port){
 const path=[],joints=[];
 let here=nodes.get(start).instanceName,prev=null;
 for(let j=0;j<32;j++){
  const id=leaf(here);
  assert(!path.includes(id));path.push(id);
  const net=nets.get([type,id].join());
  assert(net,'No '+type+' simulation on '+id);
  if(id==='Build_Blender_C_2145915192'){
   assert.equal(leaf(prev),port);
   return {path,joints};
  }
  const next=edges.get(here).filter(([a,b])=>a!==prev&&/Pipe|ConnectionAny|^Connection[01]$/.test(leaf(a)));
  assert.equal(next.length,1,id);
  const [[a,b]]=next;
  assert.equal(val(s.byName.get(b),'mConnectedComponent')?.pathName,a);
  if(id.startsWith('Build_PipelinePump'))assert.equal(leaf(a),'Connection1');
  joints.push([a,b]);
  prev=b;here=owner(b);
 }
 throw new Error('Trace limit');
}
const gas=trace('Desc_NitrogenGas_C','Build_FrackingExtractor_C_2147260805','PipeInputFactory1');
const water=trace('Desc_Water_C','Build_FrackingExtractor_C_2145993236','PipeInputFactory');
assert.equal(gas.path.filter(k=>k.includes('PipeStorageTank')).length,3);
assert.equal(water.path.filter(k=>k.includes('PipelinePump')).length,2);
for(const [kind,r]of [['gas',gas],['water',water]]){
 const set=new Set(r.path.filter(k=>k.startsWith('Build_Pipeline_C_')||k.includes('Tank')).map(k=>nets.get([kind==='gas'?'Desc_NitrogenGas_C':'Desc_Water_C',k].join())));
 assert.equal(set.size,1);
 console.log(kind,r.joints.length,[...set]);
}
assert.equal(digest(),hash);
const report={file:basename(file),hash,checks,total,wires,water,gas};
fs.writeFileSync(new URL('commission/utilities-verified.json',root),JSON.stringify(report,null,1)+'\n');
console.log(total);
