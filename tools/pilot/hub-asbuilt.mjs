// Reconcile the Hamburg installation with a saved game. Keep actual actor positions.
import fs from 'node:fs';
import {parseSave,cls,val,leaf,placedInstance} from '../planner/savelib.mjs';
import assert from 'node:assert/strict';
import {filters} from './hub-filters.mjs';
import {fileURLToPath} from 'node:url';
const root=new URL('../planner/runs/hm1-live/displays/',import.meta.url);
const plan=JSON.parse(fs.readFileSync(new URL('displays.json',root)));
const file=process.argv[2],c=parseSave(file);
assert.equal(c.header.sessionName,plan.session);
const rows=[],byPos=new Map();
const id=x=>x.split('.').at(-1);
const hole=c.objs.find(o=>cls(o)==='Build_FoundationPassthrough_Lift_C'&&o.instanceName.endsWith('_2147267658'));
if(hole){
 const {x,y,z}=hole.transform.translation;
 rows.push({type:'lift',xyz:[x/100,y/100,z/100],id:id(hole.instanceName)});
}
for(const o of c.objs){
 const p=o.transform?.translation;
 if(!p||p.x<98900||p.x>103500||p.y< -92850||p.y> -76600||p.z<14700||p.z>17200)continue;
 const type=({Build_StorageContainerMk2_C:'bin',Build_StandaloneWidgetSign_SmallVeryWide_C:'sign',Build_Workshop_C:'workshop',Build_WorkBench_C:'bench',Build_IndicatorPole_C:'lamp'})[cls(o)];
 if(!type)continue;
 const t=o.transform.rotation;
 const yaw=Math.atan2(2*t.w*t.z,1-2*t.z*t.z)*180/Math.PI;
 const xyz=[p.x,p.y,p.z].map(x=>Math.round(x)/100);
 const row={type,id:id(o.instanceName),xyz,yaw:Math.round(yaw)};
 const key=type+xyz;
 assert(!byPos.has(key),key);
 byPos.set(key,row);rows.push(row);
 if(type==='sign')row.label=val(o,'mPrefabTextElementSaveData',[]).find(t=>t.properties.ElementName.value==='Name')?.properties.Text.value;
 if(type==='lamp')row.height=val(o,'Height',0);
}
for(const [type,items] of [['sign',plan.faces],['lamp',plan.lamps]]){
 for(const item of items){
  const row=byPos.get(type+item.p.map(v=>Math.round(v*100)/100));assert(row,type+item.p);
  row.key=item.key;
  if(type==='sign')assert.equal(Math.abs(row.yaw-item.yaw)%360,0);
  else assert.equal(row.height,2);
 }
}
assert(byPos.has('workshop1019,-912,148'));
assert(byPos.has('bench1005,-912,148'));
for(const b of plan.bays){
 const {p:[,y,z]}=plan.faces.find(v=>v.key===b.key);
 const bins=rows.filter(o=>o.type==='bin'&&o.xyz[0]===(b.key[1]==='A'?1001:1023)&&Math.abs(o.xyz[2]-(z-3.21))<.02&&[y,y-6].includes(o.xyz[1]));
 assert.equal(bins.length,2,b.key);
 for(const r of bins){r.key=b.key;r.item=b.item;if(b.bins)assert(b.bins.includes(r.id))}
}
const assigned=filters(fileURLToPath(new URL('../issued/',root))).filter(b=>b.inlet);
if(assigned.length){
 const byName=new Map(c.objs.map(o=>[o.instanceName.split('PersistentLevel.').at(-1),o]));
 function connect(key){
  const other=val(byName.get(key),'mConnectedComponent')?.pathName.split('PersistentLevel.').at(-1);
  assert(other,key);
  assert.equal(val(byName.get(other),'mConnectedComponent')?.pathName.split('PersistentLevel.').at(-1),key);
  return other;
 }
 for(const g of assigned){
  const b=plan.bays.find(v=>v.bins?.includes(g.bin));
  assert(b && b.item===g.item && g.bay.startsWith('ST-'+b.key));
  const actual=val(byName.get(g.inlet),'mSortRules').map(r=>[r.properties.OutputIndex.value,id(r.properties.ItemClass.value.pathName)]);
  assert.deepEqual(actual,[[0,'Desc_Overflow_C'],[1,b.code],[2,'Desc_None_C']]);
  const start=connect(g.inlet+'.Output2');
  assert.match(start,/^Build_ConveyorBeltMk4_C_\d+\.ConveyorAny0$/);
  assert.equal(connect(start.slice(0,-1)+'1'),g.bin+'.Input1');
  connect(g.inlet+'.Output1');
  connect(g.inlet+'.Input1');
  if(process.argv.includes('--accept')){
   for(const key of [b.key,'top'+b.key,'D'+b.key]){
    assert(rows.find(r=>r.type==='sign' && r.key===key)?.label?.includes(b.short),key+' sign out of date');
   }
  }
 }
 console.log(assigned.length,'Tier 8 inlet rules and reciprocal Mk.4 delivery paths verified');
}
const counts=Object.fromEntries(['bin','sign','lamp','workshop','bench'].map(k=>[k,rows.filter(r=>r.type===k).length]));
assert.deepEqual(counts,{bin:48,sign:90,lamp:4,workshop:1,bench:1});
console.log(counts,rows.filter(v=>v.type==='sign'&&(v.key==='D1A01'||v.key==='1A02'||v.key==='PA0')).map(r=>r.label));
let access;
const issue=new URL('../issued/railwalk.json',root);
if(fs.existsSync(issue)){
 const actor=c.objs.find(o=>cls(o)==='FGBlueprintProxy'&&val(o,'mBlueprintName')==='HUB-Railwalk');
 const types=c.objs.find(o=>cls(o)==='FGLightweightBuildableSubsystem').specialProperties.buildables;
 const objects=c.objs.filter(o=>o.transform).map(o=>[cls(o),o.transform]);
 for(const t of types)for(const i of t.instances||[])if(placedInstance(i))objects.push([leaf(t.typeReference.pathName),i.transform]);
 const match=(kind,p)=>objects.filter(([type,t])=>{
  if(type!==kind)return false;
  const {x,y,z}=t.translation;
  return Math.hypot(x/100-p[0],y/100-p[1],z/100-p[2])<.015;
 });
 const walk=JSON.parse(fs.readFileSync(issue));
 if(actor||match('Build_CatwalkCorner_C',[1042,-750,146]).length){
  for(const {kind,p,angle} of walk.path){
   const list=match('Build_Catwalk'+kind+'_C',p);
   assert.equal(list.length,1,kind+p);
   const q=list[0][1].rotation;
   const yaw=Math.atan2(2*q.w*q.z,1-2*q.z*q.z)*180/Math.PI;
   assert(Math.abs((yaw-angle+540)%360-180)<.1,kind+p+' yaw '+yaw);
  }
  for(const [p] of walk.spans)assert.equal(match('Build_Beam_C',p).length,1,'support '+p);
  access=walk;
  access.steps=[];
  for(const name of ['platform-steps','platform-sill']){
   const path=new URL('../issued/'+name+'.json',root);
   if(!fs.existsSync(path))continue;
   const {spans}=JSON.parse(fs.readFileSync(path));
   if(spans.some(([p])=>match('Build_Beam_C',p).length)){
    for(const [p] of spans)assert.equal(match('Build_Beam_C',p).length,1,name+p);
    access.steps.push(...spans);
   }
  }
  access.landings=[];
  for(let z=136;z<=172;z+=4){
   const x=z%8===0?1002:1010;
   for(const y of [-762,-766]){
    const found=match('Build_CatwalkT_C',[x,y,z]);
    assert.equal(found.length,1,'Landing '+[x,y,z]);
    const q=found[0][1].rotation;
    const yaw=((Math.round(Math.atan2(q.z,q.w)*360/Math.PI)+540)%360)-180;
    const outside=x===1002?-180:0;
    const side=[x+(x===1002?-2:2),y,z];
    const rails=match('Build_Railing_01_C',side);
    const sideGuard=rails.length===1 && Math.abs(rails[0][1].rotation.w*rails[0][1].rotation.z)<.001;
    const blocked=yaw!==outside && (y===-762 ? yaw!==90 : yaw!==-90 || [148,160,172].includes(z));
    access.landings.push({x,y,z,yaw,blocked,sideGuard,protected:yaw===outside||sideGuard});
   }
  }
  console.log('Treads',access.steps.length,'turns needing work',access.landings.filter(o=>o.blocked).map(o=>o.z));
  if(process.argv.includes('--accept')){
   assert.equal(access.steps.length,7);
   for(const a of access.landings) assert(a.protected&&!a.blocked,JSON.stringify(a));
   assert.equal(match('Build_Railing_01_C',[1004,-766,136]).length,0,'lower exit');
   console.log('All 20 landing cells protected, tower turns and exits clear of blocking rails');
  }
  console.log('Railwalk verified',walk.path.length,'tiles',walk.spans.length,'beam origins');
 }
}
if(process.argv.includes('--accept'))assert(access,'Railwalk missing');
fs.writeFileSync(new URL('as-built.json',root),JSON.stringify({saved:fs.statSync(file).mtime.toISOString(),counts,rows,access},null,1));
