// North oil plant, Line A. World XYZ metres, +Y south. 136 x 40 m deck at +136.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/o2/',import.meta.url));
const folder='production/F-O2/',out=folder+'issue/';
const read=n=>JSON.parse(fs.readFileSync(root+n+'.json'));
const load=n=>K.loadBlueprint(root+n+'.sbp',root+n+'.sbpcfg');
const base=load(folder+'bp/F-O2-Mk2-ASSEMBLED');
const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327']);
const factory=new K.Factory(1907200000),name='HUB-O2-Frame';
const origin=[524,-228,124],objects=[],pads=[],members=[],slab=[];
const plan=read('project').packages.find(p=>p.id==='F-O2');
assert.deepEqual(plan.footprint,{x0:504,x1:544,y0:-296,y1:-160,z:136});
assert(read('base-summary').pass);
const check=read('commission/check-136'),test=read('commission/bearing-check');
assert.equal(test.hits.length,0);
assert.equal(check.air.length,0);
assert(check.profile.every(([z])=>z>126&&z<134.5));
assert.equal(test.checks.length,135);
assert(test.checks.every(a=>a.z>=127&&a.z<132&&a.kind==='LandscapeStreamingProxy'));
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
 assert([508,524,540].includes(x)&&y>=-292&&y<=-164&&(y+292)%16===0);
 const samples=test.checks.slice(i,i+5);
 assert(samples.every(v=>Math.abs(v.x-x)<=3&&Math.abs(v.y-y)<=3&&Math.abs(v.z-z)<2));
 const center=[x,y,z];
 pads.push({center,ground});
 add(foot,center);
 girder([x,y,z+2],[x,y,134],'column');
}
assert.equal(new Set(pads.map(p=>p.center.slice(0,2).join())).size,27);
for(let y=-292;y<=-164;y+=16)girder([504,y,134.5],[544,y,134.5],'cap');
for(const x of [516,532])girder([x,-292,133.5],[x,-164,133.5],'tie');
for(const {center:[x,y,z]} of pads)if(x!==524&&[-292,-228,-164].includes(y)){
 const dx=x===508?1:-1;
 girder([x,y,z+2],[x+dx*(132-z),y,134],'knee');
}
for(const o of base.objects.filter(o=>o.transform&&K.short(o.typePath)===tile.cls&&K.tr(o)[2]===-50)){
 const [x,y]=K.tr(o),point=[524-y/100,-228+x/100,135.5];
 const [a,b]=point;
 assert(a>=508&&a<=540&&b>=-292&&b<=-164&&(a-508)%8===0&&(b+292)%8===0);
 slab.push(point);
 add(tile,point,K.quatYaw(90));
}
assert.equal(new Set(slab.map(p=>p.join())).size,85);
const bp=K.makeBlueprint(base,name,objects,[5,17,2],'O2 / North oil / 27 footings, steel supports and deck at +136 m. Yaw 0.');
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
