// Service mezzanine, top of P1 inspection stair. World metres.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/l2-live/',import.meta.url));
const deck=[[1306,492,148],[1314,492,148],[1306,500,148],[1314,500,148]];
const bearings=JSON.parse(fs.readFileSync(folder+'service-pads.json'));
const src=folder+'../hm1-live/HUB-Mk2-ASSEMBLED';
const base=K.loadBlueprint(src+'.sbp',src+'.sbpcfg');
const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327']);
const factory=new K.Factory(1971600000),name='HUB-P1-Service';
const origin=[1310,496,92],objects=[],pads=[],members=[],guards=[];
function stock(cls){
 const entity=base.objects.find(o=>K.short(o.typePath)===cls);
 return {cls,entity,comps:base.objects.filter(o=>o.parentEntityName===entity.instanceName)};
}
const beam=stock('Build_Beam_C');
const local=p=>K.mul(K.sub(p,origin),100);
function add(t,p,rot=0){
 const h=factory.clone(t,local(p),typeof rot==='number'?K.quatYaw(rot):rot);
 delete h.e.properties.mBuildTimeStamp;
 objects.push(...h.all);
 return h;
}
function girder(a,b,role){
 const d=K.sub(b,a),n=Math.ceil(K.len(d)/31.98);
 const u=K.unit(d),v=K.unit(K.cross(Math.abs(u[2])>.99?[0,1,0]:[0,0,1],u));
 for(let i=0;i<n;i++){
  const p=K.add(a,K.mul(d,i/n)),q=K.add(a,K.mul(d,(i+1)/n));
  const {e}=add(beam,p,K.quatFromAxes(u,v));
  e.properties.mLength.value=100*K.len(d)/n;
  members.push({p,q,role});
 }
}
for(const [x,y,z] of deck)add(stock('Build_Foundation_Concrete_8x1_C'),[x,y,z-.5]);
function guard(x,y,z,yaw){
 guards.push({x,y,z,yaw});add(lib.get('Build_Railing_01_C',['4047']),[x,y,z],yaw);
}
for(const x of [1304,1308,1312,1316])for(const y of [488,504])guard(x,y,148,90);
for(const y of [490,494,498,502]){
 guard(1318,y,148,0);
 if(y!==494)guard(1302,y,148,0);
}
const center=[1306,494,105.5];
add(lib.get('Build_PillarBase_C',['11103']),center);
pads.push({center,small:true,ground:bearings[0].z/100});
for(const [x,y,z] of [[1306,494,107.5],[1313,493,94],[1306,502,132],[1314,502,132]]){
 girder([x,y,z],[x,y,146.5],'column');
 for(const side of [-1,1])girder([x,y,142],[x+3*side,y,146.5],'knee');
 if(x!==1314)girder([1302,y,146.5],[1318,y,146.5],'cap');
}
for(const x of [1303,1310,1317])girder([x,488,146.5],[x,504,146.5],'tie');
for(const z of [110,124,138]){
 girder([1306,494,z],[1313,493,z],'tie');
 if(z<138)girder([1306,494,z],[1313,493,z+14],'brace');
}
const bp=K.makeBlueprint(base,name,objects,[2,2,8],'Works / Equipment workshop deck. West opening faces the inspection stair.');
const prices={...loadGameData().gameData.buildings};
if(!prices.Build_CatwalkCorner_C?.buildCost?.length)prices.Build_CatwalkCorner_C=prices.Build_CatwalkStraight_C;
bp.header.itemCosts=stampCost(objects,prices,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const w=K.writeBlueprint(bp,folder,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
assert.equal(copy.objects.length,objects.length);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const entities=copy.objects.filter(o=>o.transform).length;
console.log(name,origin,entities,cost);
fs.writeFileSync(folder+'service.json',JSON.stringify({name,origin,anchor:origin,deck,entities,pads,members,guards,cost},null,1)+'\n');
// Replace the solid east guard with a west/east through landing. Keep
// the north edge protected. The south approach is the existing stair.
{
 const name='HUB-P1-Tee',origin=[1300,494,148];
 const t=factory.clone(lib.get('Build_CatwalkT_C',['11103']),[0,0,0],K.quatYaw(-90));
 delete t.e.properties.mBuildTimeStamp;
 const bp=K.makeBlueprint(base,name,t.all,[1,1,1],'P1 service access / top of inspection stair / north guard.');
 bp.header.itemCosts=stampCost(t.all,prices,lib);
 K.fixStructSizes(t.all,bp.header.saveVersion);
 const w=K.writeBlueprint(bp,folder,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
 assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 const cost=Object.fromEntries(copy.header.itemCosts.map(([ref,n])=>[K.short(ref.pathName),n]));
 assert.deepEqual(cost,{Desc_IronRod_C:2,Desc_IronPlate_C:1});
 fs.writeFileSync(folder+'tee.json',JSON.stringify({name,origin,anchor:origin,entities:1,cost},null,1)+'\n');
}
