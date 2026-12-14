// Reconcile each installed part with a build receipt, the issued kit and a later autosave.
import * as K from '../planner/bp-kit.mjs';
import {parseSave,cls,leaf,owner,placedInstance} from '../planner/savelib.mjs';
import fs from 'node:fs';
import {basename} from 'node:path';
import {createHash} from 'node:crypto';
import assert from 'node:assert/strict';
const root=new URL('../planner/runs/o2b/',import.meta.url);
const read=k=>JSON.parse(fs.readFileSync(new URL('commission/'+k+'.json',root)));
const file=process.argv[2],digest=()=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const hash=digest(),s=parseSave(file);
assert.equal(s.header.sessionName,'test');
const lw=s.objs.find(o=>cls(o)==='FGLightweightBuildableSubsystem').specialProperties.buildables;
const checks=[],total={};
for(const part of ['Frame','Process','Riser']){
 const r=read('placed-HUB-O2B-'+part),m=read(part.toLowerCase());
 const proxy=s.objs.find(o=>leaf(o.instanceName)===r.proxy);
 assert(proxy,'Missing '+r.proxy);
 assert.deepEqual(r.charged,m.cost);
 assert.equal(r.stamp,m.name);
 assert.equal(proxy.properties.mBlueprintName.value.value,m.name);
 for(const [k,n]of Object.entries(m.cost))total[k]=(total[k]||0)+n;
 const src=new URL('commission/'+m.name,root).pathname;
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
  if(c==='Build_OilRefinery_C'){
   assert.equal(i.properties.mCurrentRecipe.value.pathName,o.properties.mCurrentRecipe.value.pathName);
   assert(Math.abs((i.properties.mPendingPotential?.value??1)-(o.properties.mPendingPotential?.value??1))<.0001);
  }
 }
 checks.push({part,proxy:r.proxy,count:expected.length,maxErrorCm:maxError});
}
// The two field pipes must be registered in the same fluid network as
// the process entry spool, with reciprocal links at both tank sockets.
const actors=new Map(s.objs.filter(o=>o.transform).map(o=>[leaf(o.instanceName),o]));
const actor=id=>{assert(actors.has(id),id);return actors.get(id)};
const meters=t=>['x','y','z'].map(k=>t[k]/100);
const near=(a,b)=>assert(K.len(K.sub(a,b))<.002,JSON.stringify([a,b]));
const add=cost=>{for(const [key,n]of Object.entries(cost))total[key]=(total[key]||0)+n};
const chain=read('oil-audit');
assert.equal(chain.length,6);
for(const key of ['oil-leg1','oil-leg2','pump','corner','pump-lead'])add(key==='pump'?read(key).charge:read(key).charged);
for(const [i,row]of chain.entries()){
 const o=actor(row.name);
 near(K.mul(K.tr(o),.01),meters(row.loc));
 if(i===0)continue;
 const prev=chain[i-1];
 const [port]=Object.entries(row.ports).find(([,v])=>v.peer===prev.name);
 const [remote]=Object.entries(prev.ports).find(([,v])=>v.peer===row.name);
 const here=o.instanceName+'.'+port,there=actor(prev.name).instanceName+'.'+remote;
 for(const [a,b] of [[here,there],[there,here]])assert.equal(s.byName.get(a).properties.mConnectedComponent.value.pathName,b);
}
const nets=s.objs.filter(o=>cls(o)==='FGPipeNetwork');
const pipes=chain.filter(row=>row.name.startsWith('Build_Pipeline_C_')).map(row=>{
 const a=actor(row.name);
 const registered=nets.filter(n=>n.properties.mFluidIntegrantScriptInterfaces?.values.some(t=>t.pathName===a.instanceName));
 assert.equal(registered.length,1,row.name);
 const network=registered[0].properties.mPipeNetworkID?.value??0;
 for(const i of [0,1])assert.equal(s.byName.get(a.instanceName+'.PipelineConnection'+i).properties.mPipeNetworkID?.value??0,network);
 return {name:row.name,network};
});
assert.equal(new Set(pipes.map(o=>o.network)).size,1);
const lead=read('pump-lead');
const cables=[...actors.values()].filter(o=>cls(o)==='Build_PowerLine_C').map(o=>({
 name:leaf(o.instanceName),ends:['source','target'].map(k=>leaf(owner(o.specialProperties[k].pathName)))
}));
assert.equal(cables.filter(c=>c.ends.includes(lead.src)&&c.ends.includes(lead.dst)).length,1);
const served=new Set([lead.src]);
for(const id of served)for(const {ends}of cables)if(ends.includes(id))for(const a of ends)served.add(a);
const connected=served.has('Build_PowerPoleMk1_C_2146310987');
const spanFile=new URL('commission/pump-span.json',root);
let span=null;
if(fs.existsSync(spanFile)){
 const receipt=read('pump-span');
 assert.equal(receipt.src,lead.dst);
 assert.equal(receipt.dst,'Build_PowerPoleMk1_C_2146310987');
 const lines=cables.filter(c=>c.ends.includes(receipt.src)&&c.ends.includes(receipt.dst));
 assert.equal(lines.length,1,'Check the post-install save for the extractor span');
 assert(connected);
 add(receipt.charged);
 span={actor:lines[0].name,length:receipt.length,charged:receipt.charged};
}
// Confirm the paid tower poses, port pairs, topology and separate west circuit.
const feeder=read('trunk-design');
const points=['Build_PowerPoleMk1_C_2147159302'];
assert.equal(feeder.spans.length,6);
assert.equal(feeder.loc.length,5);
for(const [i,goal]of feeder.loc.entries()){
 const tower=read('trunk-T'+(i+1)),id=tower.result.actor,o=actor(id);
 assert.equal(tower.result.state,'built');
 assert.equal(cls(o),'Build_PowerTower_C');
 assert.deepEqual(tower.delta,{Desc_Wire_C:20,Desc_Cement_C:10,Desc_SteelPlate_C:20});
 near(K.mul(K.tr(o),.01),meters(tower.result.position_cm));
 assert(K.len(K.sub(goal,meters(tower.result.position_cm)))<.24);
 points.push(id);
 add(tower.delta);
}
const west='Build_GeneratorFuel_C_2146591345';
points.push('Build_PowerPoleMk1_C_2146310987');
assert.equal(new Set(points).size,7);
const lines=feeder.spans.map((plan,i)=>{
 const r=read('trunk-W'+i);
 assert.deepEqual(plan.hits,[]);
 assert.deepEqual(r.sources,points.slice(i,i+2));
 assert.deepEqual(r.after,r.before.map(k=>k+1));
 assert.equal(r.port,(i===0||i===5)?'PowerConnection':'PowerTowerConnection');
 const target=r.sources.map(n=>n+'.'+r.port).sort();
 const match=cables.filter(c=>c.ends.every(n=>r.sources.includes(n)));
 assert.equal(match.length,1,'Check feeder wire '+i);
 const w=actor(match[0].name).specialProperties;
 assert.deepEqual([w.source,w.target].map(v=>v.pathName.split('.').slice(-2).join('.')).sort(),target);
 assert(Math.abs(r.length-K.len(K.sub(...r.xyz)))<.01);
 for(const j of [0,1])assert(K.len(K.sub(r.xyz[j],j?plan.end:plan.start))<.24);
 assert(r.charge.Desc_Cable_C>=1 && r.charge.Desc_Cable_C<=Math.ceil(r.length/20));
 add(r.charge);
 return {...r,actor:match[0].name};
});
for(const n of [...points,'Build_GeneratorCoal_C_2147126236','Build_GeneratorFuel_C_2146310922','Build_GeneratorFuel_C_2146310917'])assert(served.has(n),n);
assert(!served.has(west) && actors.has(west));
const trunk={points,lines,length:lines.reduce((n,r)=>n+r.length,0),cable:lines.reduce((n,r)=>n+r.charge.Desc_Cable_C,0)};
const report={trunk,save:basename(file),sha256:hash,checks,pipes,connected,span,extractorCircuitSize:served.size,initialCosts:total};
assert.equal(hash,digest());
console.log(report.save,checks.map(k=>k.count),pipes,served.size,trunk.length,trunk.cable);
fs.writeFileSync(new URL('commission/installation-check.json',root),JSON.stringify(report,null,1)+'\n');
