// Cut bill, closing pieces and independent structural stamps for the O2-A crude main.
import * as K from '../planner/bp-kit.mjs';
import {ROOT,loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {pipeSpline,setPipeSpline} from '../planner/pipe-spline.mjs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import fs from 'node:fs';
const root=fileURLToPath(new URL('../planner/runs/o2/',import.meta.url));
const path=root+'production/F-O2/issue/';
const read=n=>JSON.parse(fs.readFileSync(root+'commission/'+n+'.json'));
const m=read('main'),lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327']);
const main=K.loadBlueprint(root+m.bp+'.sbp',root+m.bp+'.sbpcfg');
const actors=main.objects.filter(t=>t.transform);
const price=loadGameData().gameData.buildings;
const trunk=read('trunk-open');
assert.equal(trunk.length,6);
const jobs=[['West',0,16],['Cross',16,28],['Shore',28,37],['Arm',37,41],['Line',41,47]];
const entry=read('oil-ports').pipes.rows[0].ports.FGPipeConnectionFactory;
const dock=read('process-ports').find(t=>t.loc.y===-21200).ports.ConnectionAny1;
const V=c=>[c.x/100,c.y/100,c.z/100];
const pairs=[[V(entry),V(trunk[0].ports.PipelineConnection0)],[V(trunk.at(-1).ports.PipelineConnection1),V(dock)]];
const builder=new K.Factory(1907500000),tpl=lib.get('Build_Pipeline_C',['10013'],o=>o.properties.mSplineData.values.length===2);
const joints=pairs.flatMap(([p,q],i)=>{
 assert(Math.abs(K.len(K.sub(p,q))-[3.83892,8][i])<.001);
 const h=builder.clone(tpl,K.mul(K.sub(p,m.origin),100),K.quatYaw(0));
 delete h.e.properties.mBuildTimeStamp;
 setPipeSpline(h,pipeSpline([[0,0,0],K.mul(K.sub(q,p),100)]));
 return h.all;
});
const totals={};
assert.equal(actors.length,47);
for(const [key,i,j] of [...jobs,['Joints',47,49]]){
 const name='HUB-O2-'+key,k=key.toLowerCase(),e=actors.slice(i,j);
 const os=key==='Joints'?joints:main.objects.filter(o=>e.some(t=>t.instanceName===(o.parentEntityName||o.instanceName)));
 assert.equal(os.filter(t=>t.transform).length,j-i);
 const bp=K.makeBlueprint(main,name,os,[10,24,3],key==='Line'?'Line / survey O2':key+' / O2-A north oil plant');
 bp.header.itemCosts=stampCost(os,price,lib);
 K.fixStructSizes(os,bp.header.saveVersion);
 const cost=Object.fromEntries(bp.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
 const check=K.checkReferences(os);assert.deepEqual(check.errors,[]);
 if(key==='Joints'){
  assert.deepEqual(cost,{Desc_CopperSheet_C:3});
  K.writeBlueprint(bp,path,name);
  const data={name,bp:'production/F-O2/issue/'+name,origin:m.origin,yaw:0,entities:2,pairs,cost,
   mins:[0,1,2].map(i=>Math.min(...pairs.map(p=>p[0][i])))};
  fs.writeFileSync(root+'commission/joints.json',JSON.stringify(data,null,1)+'\n');
 }else{
  if(!fs.existsSync(path+name+'.sbp'))K.writeBlueprint(bp,path,name);
  const issue=read('placed-'+k);
  assert.deepEqual(issue.charged,cost);
  for(const [key,n] of Object.entries(cost))totals[key]=(totals[key]||0)+n;
 }
 const copy=K.loadBlueprint(path+name+'.sbp',path+name+'.sbpcfg');
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
 const actual=copy.objects.filter(o=>o.transform),expected=os.filter(o=>o.transform);
 assert.equal(actual.length,expected.length);
 actual.forEach((t,i)=>{
  assert.equal(K.short(t.typePath),K.short(expected[i].typePath));
  assert(K.len(K.sub(K.tr(t),K.tr(expected[i])))<.002);
 });
}
assert.deepEqual(totals,m.cost);
console.log(pairs,totals);
