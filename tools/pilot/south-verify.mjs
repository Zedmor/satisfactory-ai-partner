// Compare the south expansion against the paid stamp and actual game connections.
import {parseSave,cls,val,leaf} from '../planner/savelib.mjs';
import * as K from '../planner/bp-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/r1/',import.meta.url));
const file=process.argv[2],world=parseSave(file);
assert.equal(world.header.sessionName,'test');
const read=n=>JSON.parse(fs.readFileSync(root+n+'.json'));
const plan=read('g3'),bill=read('g3-built');
const {name,origin,stamp}=plan;
assert.equal(name,bill.name);
assert.deepEqual(origin,[bill.x,bill.y,bill.z]);
assert.equal(bill.yaw,0);
assert.deepEqual(stamp,bill.delta);
const bp=K.loadBlueprint(root+name+'.sbp',root+name+'.sbpcfg');
assert.deepEqual(Object.fromEntries(bp.header.itemCosts.map(([r,n])=>[leaf(r.pathName),n])),stamp);
const proxies=world.objs.filter(o=>cls(o)==='FGBlueprintProxy'&&val(o,'mBlueprintName')?.value===name);
assert.equal(proxies.length,1);
const placed=world.objs.filter(o=>val(o,'mBlueprintProxy')?.pathName===proxies[0].instanceName);
assert.equal(placed.length,plan.entities);
const remaining=new Set(placed);
const xyz=v=>[v.x,v.y,v.z];
for(const p of bp.objects.filter(o=>o.transform)){
 const expected=K.tr(p).map((x,j)=>x+100*origin[j]);
 const actual=[...remaining].find(o=>cls(o)===K.short(p.typePath)&&Math.hypot(...xyz(o.transform.translation).map((x,i)=>x-expected[i]))<2);
 assert(actual,p.instanceName);
 const dot=['x','y','z','w'].reduce((a,k)=>a+p.transform.rotation[k]*actual.transform.rotation[k],0);
 assert(Math.abs(dot)>.99999,p.instanceName);
 remaining.delete(actual);
}
assert.equal(remaining.size,0);
const machine=leaf(placed.find(o=>cls(o)==='Build_GeneratorFuel_C').instanceName);
const branch=leaf(placed.find(o=>cls(o)==='Build_Pipeline_C').instanceName);
const poles=placed.filter(o=>cls(o)==='Build_PowerPoleMk1_C').sort((a,b)=>a.transform.translation.x-b.transform.translation.x).map(o=>leaf(o.instanceName));
const power=['Build_PowerPoleMk1_C_2147149132',...poles,machine];
const spans=world.objs.filter(o=>cls(o)==='Build_PowerLine_C').map(o=>['source','target'].map(k=>o.specialProperties[k]?.pathName?.split('.').at(-2)));
for(let i=1;i<power.length;i++)assert(spans.some(pair=>pair.includes(power[i])&&pair.includes(power[i-1])),'Missing wire '+power[i]);
const connections=new Map();
const ref=p=>p.split('.').slice(-2).join('.');
for(const o of world.objs){
 const peer=val(o,'mConnectedComponent')?.pathName;
 if(peer)connections.set(ref(o.instanceName),ref(peer));
}
const joint='Build_PipelineJunction_Cross_C_2147149144.Connection3';
const field=connections.get(joint)?.split('.')[0];
assert(field?.startsWith('Build_Pipeline_C_'),'Open manifold');
const links=[[joint,field+'.PipelineConnection1'],[field+'.PipelineConnection0',branch+'.PipelineConnection0'],[branch+'.PipelineConnection1',machine+'.FGPipeConnectionFactory']];
for(const [a,b] of links){
 assert.equal(connections.get(a),b);
 assert.equal(connections.get(b),a);
}
const supply=['Build_OilRefinery_C_2147149150','Build_GeneratorFuel_C_2147149146','Build_GeneratorFuel_C_2147149145',machine,branch,field];
const nets=world.objs.filter(o=>cls(o)==='FGPipeNetwork'&&leaf(val(o,'mFluidDescriptor')?.pathName)==='Desc_LiquidFuel_C');
assert(nets.some(n=>{
 const members=new Set(val(n,'mFluidIntegrantScriptInterfaces').map(r=>r.pathName?.split('PersistentLevel.').at(-1).split('.')[0]));
 return supply.every(id=>members.has(id));
}),'Expected common fuel network');
const report={source:file.split('/').at(-1),saved:fs.statSync(file).mtime.toISOString(),name,stamp,field:plan.field,actors:placed.map(o=>leaf(o.instanceName)),power,links,supply};
fs.writeFileSync(root+'g3-asbuilt.json',JSON.stringify(report,null,2)+'\n');
console.log(report.saved,name,placed.length,'actors, 3 cables, 3 pipe joints, common fuel network verified');
