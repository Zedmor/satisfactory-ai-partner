// Two lighting branches in each field assembly. The R1 branches follow the roof heights.
// E1 remains offline until the rod and generator recipes are unlocked.
import * as K from '../planner/bp-kit.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {fileURLToPath} from 'node:url';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const elevator=process.argv.includes('--e1');
const key=elevator?'E1':'R1';
const root=fileURLToPath(new URL('../planner/runs/'+key.toLowerCase()+'/',import.meta.url));
const works=elevator?{bp:'production/F-E1/bp/F-E1-Mk2-ASSEMBLED',origin:[748,-684,140],entities:468,hold:'Schematic_8-1_C'}:JSON.parse(fs.readFileSync(root+'commission/works.json'));
const fp=root+works.bp, bp=K.loadBlueprint(fp+'.sbp',fp+'.sbpcfg');
const by=c=>bp.objects.filter(o=>K.short(o.typePath)==='Build_'+c+'_C');
const poles=by('PowerPoleMk1'), lights=by('CeilingLight'), wire=by('PowerLine')[0];
assert.equal(poles.length,3);
assert.equal(lights.length,elevator?6:16);
assert.equal(bp.objects.filter(o=>o.transform).length,works.entities);
const sources=[bp];
if(elevator){
 const kit=root+'../r1/production/F-R1/issue/HUB-R1-Lit';
 const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327','2475','2654']);
 sources.push(K.loadBlueprint(kit+'.sbp',kit+'.sbpcfg'),...Object.values(lib.bps));
 works.machines=bp.objects.filter(o=>o.properties?.mCurrentRecipe).map(o=>[K.short(o.properties.mCurrentRecipe.value.pathName),K.add(works.origin,K.mul(K.tr(o),.01))]);
 assert.deepEqual(works.machines.map(([k])=>k),['Recipe_ElectromagneticControlRod_C','Recipe_SpaceElevatorPart_6_C','Recipe_SpaceElevatorPart_7_C']);
}
const native=()=>stampCost(bp.objects,loadGameData().gameData.buildings,{loaded:sources.map((_,i)=>i),bps:sources});
const price=header=>Object.fromEntries(header.map(([o,n])=>[K.short(o.pathName),n]));
const before=price(native());
if(!elevator)assert.deepEqual(before,works.cost);
else {
 const project=JSON.parse(fs.readFileSync(root+'project.json'));
 const site=project.packages[0],data=loadGameData().gameData;
 for(const [k,n] of Object.entries(before)){
  const label=data.items[k].displayName;
  const support=site.support?.installed?0:site.support?.bom?.[label]??0;
  assert.equal(site.bom[label]-support-(site.fieldLighting&&label==='Cable'?site.fieldLighting.cable:0),n,label);
 }
}
const branches=elevator?[[poles[0],...lights.slice(0,2)],[poles[2],...lights.slice(2)]]:[[poles[0],...[8,9,1,0].map(i=>lights[i])],[poles[2],...[12,13,14,15,7,6,5,4,3,2,10,11].map(i=>lights[i])]];
const V=([x,y,z])=>({x,y,z});
const port=o=>bp.objects.find(p=>p.instanceName===o.instanceName+'.PowerConnection');
const socket=o=>K.add(K.tr(o),lights.includes(o)?[0,-600,-60]:[0,0,700]);
const wires=[];
for (const branch of branches)for(let i=1;i<branch.length;i++){
 const pair=branch.slice(i-1,i+1);
 const [a,b]=pair.map(port), [from,to]=pair.map(socket);
 const e=K.jclone(wire);
 assert.equal(e.components.length,0);
 e.instanceName=e.instanceName.replace(/\d+$/,String(1917300000+wires.length));
 e.transform.translation=V(to);
 e.specialProperties.source=K.objRef(a.instanceName);
 e.specialProperties.target=K.objRef(b.instanceName);
 const w=e.properties.mWireInstances.values[0].properties;
 w.Locations[0].value=V(from);w.Locations[1].value=V(to);
 w.CachedRelativeLocations[0].value=V(K.sub(from,to));w.CachedRelativeLocations[1].value=V([0,0,0]);
 e.properties.mCachedLength.value=K.len(K.sub(to,from));
 assert(e.properties.mCachedLength.value<=(elevator?2900:2500));
 K.addWire(a,e.instanceName);K.addWire(b,e.instanceName);
 wires.push(e);
}
bp.objects.splice(bp.objects.findIndex(o=>o.type!=='SaveEntity'),0,...wires);
bp.header.itemCosts=native();
const name='HUB-'+key+'-Lit',folder='production/F-'+key+'/issue/';
fs.mkdirSync(root+folder,{recursive:true});
bp.config.description=elevator?'E1 assembly hall. Check Tier 8, placement and feeder. Two lighting branches.':'R1 radio controls. Position at 768, -583, 140 yaw 0. Two lamp branches. Feed SW pole.';
K.fixStructSizes(bp.objects,bp.header.saveVersion);
const f=K.writeBlueprint(bp,root+folder,name),copy=K.loadBlueprint(f.sbp,f.cfg,name);
const check=K.checkReferences(copy.objects);
console.log(check.stats);
assert.deepEqual(check.errors,[]);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
assert.deepEqual(cost,{...before,Desc_Cable_C:before.Desc_Cable_C+3*lights.length});
assert.equal(by('PowerLine').length,5+lights.length);
assert.equal(check.stats.conveyorLinks,elevator?140:172);
const issue={...works,name,bp:folder+name,cost,entities:works.entities+wires.length,anchor:elevator?null:[768,-583,140],lightingPower:lights.length*2,branches:branches.map(b=>b.map(socket))};
if (elevator)issue.fieldLighting={site:'F-E1',cable:18,mw:12,margin:0.15};
fs.writeFileSync(root+'commission/lit.json',JSON.stringify(issue,null,2)+'\n');
