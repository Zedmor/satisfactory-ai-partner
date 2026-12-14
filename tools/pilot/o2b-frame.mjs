// East oil plant, Line B. Same structural grid as O2 with surveyed pad levels.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/o2b/',import.meta.url));
const folder='../o2/production/F-O2/',out='commission/';
const read=n=>JSON.parse(fs.readFileSync(root+n+'.json'));
const load=n=>K.loadBlueprint(root+n+'.sbp',root+n+'.sbpcfg');
const base=load(folder+'bp/F-O2-Mk2-ASSEMBLED');
const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327']);
const factory=new K.Factory(1963200000),name='HUB-O2B-Frame';
const origin=[1708,-864,6],objects=[],pads=[],members=[],slab=[];
assert(read('../o2/base-summary').pass);
const test=read('commission/bearing-check');
assert.deepEqual([test.x,test.y,test.z],[1708,-864,18]);
assert.equal(test.hits.length,0);
assert.equal(test.checks.length,135);
assert(test.checks.every(a=>a.resolved&&a.z>=10&&a.z<12&&a.kind==='LandscapeStreamingProxy'));
function template(cls){
 const entity=base.objects.find(o=>K.short(o.typePath)===cls);
 return {entity,cls,comps:base.objects.filter(o=>o.parentEntityName===entity.instanceName)};
}
const beam=template('Build_Beam_C'),tile=template('Build_Foundation_Concrete_8x1_C');
const foot=lib.get('Build_Foundation_Concrete_8x4_C',['10412']);
function add(t,p,rot=K.quatYaw(0)){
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
for(let i=0;i<135;i+=5){
 const {x,y,z:ground}=test.checks[i],z=Math.floor(ground);
 assert([1692,1708,1724].includes(x)&&y>=-928&&y<=-800&&(y+928)%16===0);
 const samples=test.checks.slice(i,i+5);
 assert(samples.every(v=>Math.abs(v.x-x)<=3&&Math.abs(v.y-y)<=3&&Math.abs(v.z-z)<2));
 const center=[x,y,z];
 pads.push({center,ground});
 add(foot,center);
 girder([x,y,z+2],[x,y,16],'column');
}
assert.equal(new Set(pads.map(p=>p.center.slice(0,2).join())).size,27);
for(let y=-928;y<=-800;y+=16)girder([1688,y,16.5],[1728,y,16.5],'cap');
for(const x of [1700,1716])girder([x,-928,15.5],[x,-800,15.5],'tie');
for(const {center:[x,y,z]} of pads)if(x!==1708&&[-928,-864,-800].includes(y)){
 const dx=x===1692?1:-1;
 girder([x,y,z+2],[x+dx*(14-z),y,16],'knee');
}
for(const o of base.objects.filter(o=>o.transform&&K.short(o.typePath)===tile.cls&&K.tr(o)[2]===-50)){
 const [x,y]=K.tr(o),point=[1708-y/100,-864+x/100,17.5];
 const [a,b]=point;
 assert(a>=1692&&a<=1724&&b>=-928&&b<=-800&&(a-1692)%8===0&&(b+928)%8===0);
 slab.push(point);
 add(tile,point,K.quatYaw(90));
}
assert.equal(new Set(slab.map(p=>p.join())).size,85);
const bp=K.makeBlueprint(base,name,objects,[5,17,2],'O2B / East oil / 27 footings, steel supports and deck at +18 m. Yaw 0.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
fs.mkdirSync(root+out,{recursive:true});
K.writeBlueprint(bp,root+out,name);
const copy=load(out+name);
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
assert.equal(copy.objects.filter(o=>o.transform).length,slab.length+members.length+pads.length);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
fs.writeFileSync(root+'commission/frame.json',JSON.stringify({name,bp:out+name,origin,yaw:0,pads,members,slab,cost},null,1)+'\n');
console.log(name,origin,pads.length,members.length,slab.length,cost);
