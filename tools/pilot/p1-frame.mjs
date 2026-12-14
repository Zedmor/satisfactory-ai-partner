// Titan Forest process hall. As-surveyed foundations and steel grillage, in metres.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/l2-live/',import.meta.url));
const read=n=>JSON.parse(fs.readFileSync(folder+n+'.json'));
const src=folder+'../hm1-live/HUB-Mk2-ASSEMBLED';
const base=K.loadBlueprint(src+'.sbp',src+'.sbpcfg');
const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327']);
const factory=new K.Factory(1963200000),name='HUB-P1-Frame';
const origin=[1340,536,88],objects=[],pads=[],members=[];
const entity=base.objects.find(o=>K.short(o.typePath)==='Build_Beam_C');
const beam={entity,cls:'Build_Beam_C',comps:base.objects.filter(o=>o.parentEntityName===entity.instanceName)};
const foot=lib.get('Build_Foundation_Concrete_8x4_C',['10412']);
function add(t,p,rot){
 const h=factory.clone(t,K.mul(K.sub(p,origin),100),rot);
 delete h.e.properties.mBuildTimeStamp;
 objects.push(...h.all);
 return h.e;
}
function girder(a,b,role){
 const d=K.sub(b,a),n=Math.ceil(K.len(d)/31.98);
 const u=K.unit(d),v=K.unit(K.cross(Math.abs(u[2])>.99?[0,1,0]:[0,0,1],u));
 for(let i=0;i<n;i++){
  const p=K.add(a,K.mul(d,i/n)),q=K.add(a,K.mul(d,(i+1)/n));
  const h=add(beam,p,K.quatFromAxes(u,v));
  h.properties.mLength.value=100*K.len(d)/n;
  members.push({p,q,role});
 }
}
const checks=read('subgrade-checks');
const bearings=read('subgrade').map(o=>o.valid?o:checks.find(c=>c.valid&&c.x===o.x&&c.y===o.y-1.5));
assert.equal(bearings.length,36);
for(const b of bearings){
 assert(b?.valid&&b.ground>=91&&b.ground<126,JSON.stringify(b));
 const {x,y,ground}=b;
 const z=Math.floor(ground);
 const center=[x,y,z];
 pads.push({center,ground});
 add(foot,center,K.quatYaw(0));
 girder([x,y,z+2],[x,y,130],'column');
}
const stations=[...new Set(bearings.map(b=>b.x))].sort((a,b)=>a-b);
assert.equal(stations.length,12);
for(const x of stations)girder([x,516,130.5],[x,556,130.5],'cap');
for(const y of [524,548])girder([1248,y,129.5],[1432,y,129.5],'tie');
for(const x of [1252,1332,1412]){
 for(const y of [520,552]){
  const a=bearings.find(v=>v.x===x&&Math.abs(v.y-y)<2);
  const b=bearings.find(v=>v.x===x+16&&Math.abs(v.y-y)<2);
  const low=Math.max(109,Math.ceil(Math.max(a.ground,b.ground))+2);
  girder([a.x,a.y,low],[b.x,b.y,129],'brace');
  girder([b.x,b.y,low],[a.x,a.y,129],'brace');
 }
}
const bp=K.makeBlueprint(base,name,objects,[23,6,6],'P1 / Titan Forest / 36 piers supporting hall floor +132 m');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const w=K.writeBlueprint(bp,folder,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
assert.equal(copy.objects.length,objects.length);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
console.log(name,origin,pads.length,members.length,cost);
// The game centres the stamp in Y from its physical bounds. Check the
// hologram against the surveyed footings, not just the file-space origin.
fs.writeFileSync(folder+'frame.json',JSON.stringify({name,origin,anchor:[1340,535,88],pads,members,cost},null,1));
