// G3 adds one fuel generator to the saved South utility slab.
// A separate, straight field pipe spans the open sockets after placement.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {pipeSpline,setPipeSpline} from '../planner/pipe-spline.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/r1/',import.meta.url));
const observed=JSON.parse(fs.readFileSync(folder+'south-survey.json'));
const junction=observed.Build_PipelineJunction_Cross_C_2147149144.ports.Connection3;
const drop=observed.Build_PowerPoleMk1_C_2147149132.electric.PowerConnection;
const sample=observed.Build_GeneratorFuel_C_2147149145;
const pos=o=>[o.x,o.y,o.z].map(n=>n/100);
const near=(a,b)=>assert(K.len(K.sub(a,b))<.01,JSON.stringify([a,b]));
near(pos(junction),[592,-613,117.75]);
assert(!junction.linked&&junction.fluid==='Desc_LiquidFuel_C'&&drop.free===1);
near(pos(drop),[603,-616,123]);
const basePath=folder+'../l2-live/HUB-Power-South';
const base=K.loadBlueprint(basePath+'.sbp',basePath+'.sbpcfg');
const lib={loaded:['south'],bps:{south:base}};
const origin=[608,-624,116],objects=[],factory=new K.Factory(1947200000);
const local=p=>K.mul(K.sub(p,origin),100);
function add(cls,p,yaw=0){
 const entity=base.objects.find(o=>K.short(o.typePath)===cls);
 const comps=base.objects.filter(o=>o.parentEntityName===entity.instanceName);
 const h=factory.clone({entity,cls,comps},local(p),K.quatYaw(yaw));
 delete h.e.properties.mBuildTimeStamp;
 objects.push(...h.all);
 return h;
}
const center=[614,-625,116],yaw=-90;
const end=v=>K.add(center,K.qrot(K.quatYaw(yaw),K.sub(pos(v),pos(sample.loc))));
const inlet=end(sample.ports.FGPipeConnectionFactory);
near(inlet,[605.3981,-625,117.75]);
const run=[[592,-620,117.75],[592,-625,117.75],inlet];
const plant=add('Build_GeneratorFuel_C',center,yaw);
const branch=add('Build_Pipeline_C',run[0]);
setPipeSpline(branch,pipeSpline(run.map(v=>K.mul(K.sub(v,run[0]),100)),2));
K.connect(branch,'PipelineConnection1',plant,'FGPipeConnectionFactory');
const poles=[[602,-613.6,116],[620,-613.6,116]];
const hosts=[...poles.map(a=>add('Build_PowerPoleMk1_C',a)),plant];
const power=[...poles.map(a=>K.add(a,[0,0,7])),end(sample.electric.PowerConnection)];
const V=([x,y,z])=>({x,y,z});
for(let i=0;i<2;i++){
 const [a,b]=hosts.slice(i,i+2).map(h=>h.c[K.powerComp(h)]);
 const [from,to]=power.slice(i,i+2).map(local);
 const {e}=add('Build_PowerLine_C',power[i+1]);
 e.specialProperties.source=K.objRef(a.instanceName);
 e.specialProperties.target=K.objRef(b.instanceName);
 const w=e.properties.mWireInstances.values[0].properties;
 w.Locations[0].value=V(from);w.Locations[1].value=V(to);
 w.CachedRelativeLocations[0].value=V(K.sub(from,to));w.CachedRelativeLocations[1].value=V([0,0,0]);
 e.properties.mCachedLength.value=K.len(K.sub(to,from));
 K.addWire(a,e.instanceName);K.addWire(b,e.instanceName);
}
// Verify footprint containment against the original stamped deck, one square metre at a time.
const tiles=base.objects.filter(o=>K.short(o.typePath)==='Build_Foundation_Concrete_8x1_C').map(o=>K.add([594,-652,100],K.mul(K.tr(o),.01)));
assert.equal(tiles.length,48);
for(let x=604.5;x<624;x++)for(let y=-634.5;y<-615;y++)
 assert(tiles.some(([a,b,z])=>Math.max(Math.abs(x-a),Math.abs(y-b))<=4&&z===115.5));
for(const a of [pos(drop),[585,-629],...poles])assert(Math.max(Math.abs(a[0]-614),Math.abs(a[1]+625))>=11);
const name='HUB-South-G3';
const bp=K.makeBlueprint(base,name,objects,[5,4,4],'G3 / south deck. 7 m fuel joint, one cable. Confirm crude and refinery upgrade before connecting.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const w=K.writeBlueprint(bp,folder,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
const check=K.checkReferences(copy.objects);
assert.deepEqual(check.errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
assert.equal(copy.objects.length,objects.length);
const stamp=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
// Measured inventory debits for the snapped 7 m joint and the pole tie.
const field={Desc_CopperSheet_C:2,Desc_Cable_C:1};
console.log(name,stamp,check.stats,factory.warnings);
fs.writeFileSync(folder+'g3.json',JSON.stringify({name,origin,center,yaw,run,fieldPipe:[pos(junction),run[0]],power,fieldWire:[pos(drop),power[0]],stamp,field,entities:6},null,2)+'\n');
