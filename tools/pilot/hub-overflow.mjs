// HM-1 east service deck. All coordinates in metres. The only field joint
// is the existing final Mk.4 tail to the merger's west inlet. Power runs
// back to the two piers of the F1 mixed feed and a field tie on grid 3.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData, ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {pipeSpline,setPipeSpline} from '../planner/pipe-spline.mjs';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const root=ROOT+'/tools/planner/runs/hm1-live/', out=root+'overflow/';
const base=K.loadBlueprint(root+'HUB-Mk2-ASSEMBLED.sbp',root+'HUB-Mk2-ASSEMBLED.sbpcfg');
const lib=new K.TemplateLib(ROOT+'/downloads',['10013','10327','2475','2654','10412','11103','4047','8371']);
const fac=new K.Factory(1955700000),objects=[],origin=[928,-812,100],name='HUB-Relief-East',bearing=80;
const turn=p=>[...K.rot2(-bearing,p),p[2]];
const local=p=>turn(K.mul(K.sub(p,origin),100));
function add(cls,pos,yaw=0){
 const e=base.objects.find(o=>K.short(o.typePath)===cls);
 const tpl=cls==='Build_Beam_C'?{cls,entity:e,comps:base.objects.filter(c=>c.parentEntityName===e.instanceName)}:
   lib.get(cls,cls==='Build_CatwalkStairs_C'?['11103']:lib.loaded,o=>!cls.startsWith('Build_ConveyorBelt')||o.properties.mSplineData.values.length===2);
 const h=fac.clone(tpl,local(pos),K.quatYaw(yaw-bearing));
 K.emptyInventories(h);
 delete h.e.properties.mBuildTimeStamp;
 objects.push(...h.all);
 return h;
}
const members=[];
function beam(a,b){
 const h=add('Build_Beam_C',a);
 const dir=K.sub(b,a);
 assert(K.len(dir)<32);
 h.e.transform.rotation=K.quatFromAxes(turn(K.unit(dir)),turn([0,1,0]));
 h.e.properties.mLength.value=100*K.len(dir);
 members.push([a,b]);
}
for(const x of [1036,1044,1052])for(const y of [-796,-788,-780,-772])add('Build_Foundation_Concrete_8x1_C',[x,y,163.5]);
for(const y of [-796,-788,-780,-772]){
 beam([1032,y,162.5],[1056,y,162.5]);
 beam([1032,y,152.5],[1045,y,162.5]);
}
// Handrails along the open edges. Stairs descend from the main roof at +172.
for(const x of [1034,1038,1042,1046,1050,1054])for(const y of [-800,-768])add('Build_Railing_01_C',[x,y,164],90);
for(let y=-798;y<=-770;y+=4)add('Build_Railing_01_C',[1056,y,164]);
add('Build_CatwalkStairs_C',[1034,-798,168],180);
add('Build_CatwalkStairs_C',[1038,-798,164],180);
const sink=add('Build_ResourceSink_C',[1044,-782,164],90);
const merge=add('Build_ConveyorAttachmentMerger_C',[1032.5,-782,165]);
const belt=add('Build_ConveyorBeltMk4_C',[1033.5,-782,165],bearing);
setPipeSpline(belt,pipeSpline([[0,0,0],turn([550,0,0])]));
K.connect(merge,'Output1',belt,'ConveyorAny0');
K.connect(belt,'ConveyorAny1',sink,'Input0');
const poles=[[808.3,-854,100.26],[875,-836,133],[915.5,-779.5,133],[996,-772,172]];
const hosts=[...poles.map(p=>add('Build_PowerPoleMk1_C',p)),sink];
const power=[...poles.map(p=>K.add(p,[0,0,7])),[1047.20662048,-785.61102539,172.98460266]];
const vec=([x,y,z])=>({x,y,z});
for(let i=1;i<hosts.length;i++){
 const a=hosts[i-1],b=hosts[i],u=a.c[K.powerComp(a)],v=b.c[K.powerComp(b)];
 const [p,q]=power.slice(i-1,i+1).map(local);
 assert(K.len(K.sub(p,q))<9600);
 const {e}=add('Build_PowerLine_C',power[i]);
 e.specialProperties.source=K.objRef(u.instanceName);e.specialProperties.target=K.objRef(v.instanceName);
 const w=e.properties.mWireInstances.values[0].properties;
 w.Locations[0].value=vec(p);w.Locations[1].value=vec(q);
 w.CachedRelativeLocations[0].value=vec(K.sub(p,q));w.CachedRelativeLocations[1].value=vec([0,0,0]);
 e.properties.mCachedLength.value=K.len(K.sub(p,q));
 K.addWire(u,e.instanceName);K.addWire(v,e.instanceName);
}
const bp=K.makeBlueprint(base,name,objects,[18,36,11],'HM-1 east relief deck. One final discharge for warehouse overflow. Field tie to grid 3.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const files=K.writeBlueprint(bp,out,name);
const check=K.loadBlueprint(files.sbp,files.cfg,name);
assert.deepEqual(K.checkReferences(check.objects).errors,[]);
assert.deepEqual(check.header.itemCosts,bp.header.itemCosts);
assert.equal(check.objects.length,objects.length);
const cost=Object.fromEntries(check.header.itemCosts.map(([v,q])=>[K.short(v.pathName),q]));
fs.writeFileSync(out+name+'.json',JSON.stringify({name,pose:[935.24095,-811.24592,100,bearing],cost,power,members,field:[1031.5,-782,165]},null,2));
console.log(name,cost,fac.warnings);
