// Roof reuse, glazed clerestory, service opening and lighting for the E1 annex.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {fileURLToPath} from 'node:url';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const root=fileURLToPath(new URL('../planner/runs/r2/',import.meta.url));
const folder='production/F-R2/', out=folder+'issue/';
const read=name=>JSON.parse(fs.readFileSync(root+name+'.json'));
const load=path=>K.loadBlueprint(root+path+'.sbp',root+path+'.sbpcfg');
assert(read('base-summary').pass);
const box=read('project').packages.find(p=>p.id==='F-R2').footprint;
assert.deepEqual(box,{x0:688,x1:792,y0:-704,y1:-664,z:158});
const roof=read('survey/roof'),air=read('survey/headroom'),link=read('survey/link-approach');
assert.equal(roof.length,75);assert(roof.every(p=>p.kind==='AbstractInstanceManager'&&Math.abs(p.z-15800)<1));
assert.equal(air.length,300);assert(!air.some(p=>p.hit));
assert.equal(link.length,510);assert(!link.some(p=>p.x<832&&p.y<=-698&&p.hit));
assert(!read('survey/feedA-677').some(p=>p.hit));
assert(!read('survey/truss').some(p=>p.x>809&&p.hit));
assert(!read('survey/landing').some(p=>p.hit));
const bp=load(folder+'bp/F-R2-Mk2-ASSEMBLED');
const by=c=>bp.objects.filter(o=>K.short(o.typePath)==='Build_'+c+'_C');
const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327','2475','2654']);
const refs=JSON.parse(fs.readFileSync(root+'../../recipe-paths.json'));
const prices={...loadGameData().gameData.buildings};
if(!prices.Build_CatwalkRamp_C?.buildCost?.length)prices.Build_CatwalkRamp_C=prices.Build_CatwalkStraight_C;
fs.mkdirSync(root+out,{recursive:true});
fs.mkdirSync(root+'commission',{recursive:true});
const V=([x,y,z])=>({x,y,z});
function issue(key,objects,origin,dims,desc,extra){
 const name='HUB-R2-'+key;
 const base=K.makeBlueprint(bp,name,objects,dims,desc);
 base.header.itemCosts=stampCost(objects,prices,lib);
 K.fixStructSizes(objects,base.header.saveVersion);
 K.writeBlueprint(base,root+out,name);
 const copy=load(out+name), check=K.checkReferences(copy.objects);
 assert.deepEqual(check.errors,[]);
 assert.deepEqual(copy.header.itemCosts,base.header.itemCosts);
 const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
 const meta={name,bp:out+name,origin,anchor:origin,yaw:0,cost,entities:copy.objects.filter(o=>o.transform).length,links:check.stats,...extra};
 for(const o of copy.objects)for(const s of o.properties?.mInventoryStacks?.values??[])assert(!s.properties.Item.value.itemReference.pathName);
 fs.writeFileSync(root+'commission/'+key.toLowerCase()+'.json',JSON.stringify(meta,null,1)+'\n');
 console.log(key,meta.entities,check.stats,cost);
 return meta;
}
const origin=[740,-684,158],world=o=>K.add(origin,K.mul(K.tr(o),.01));
const existing=load('../e1/production/F-E1/issue/HUB-E1-Startup');
const deck=new Set(existing.objects.filter(o=>K.short(o.typePath)==='Build_Foundation_Concrete_8x1_C'&&K.tr(o)[2]===1750)
 .map(o=>K.add([748,-684,140],K.mul(K.tr(o),.01)).join()));
const omit=new Set();
for(const slab of by('Foundation_Concrete_8x1'))if(K.tr(slab)[2]===-50){
 assert(deck.has(world(slab).join()));
 omit.add(slab.instanceName);
}
assert.equal(omit.size,65);
const panel=by("Wall_Concrete_8x4")[0];
// Access is from the east terrace only. Close the two openings onto drops.
for(const o of by('Wall_Concrete_Gate_8x4'))if(K.tr(o)[0]!==5200){
 assert(!o.components.length);
 o.typePath=panel.typePath;o.properties=K.jclone(panel.properties);
}
assert.equal(by('Wall_Concrete_Gate_8x4').length,1);
for(const o of by("Wall_Concrete_8x4_Window_01")){
 const [x,y,z]=K.tr(o);
 if(x===-5200&&y===800&&z===400)omit.add(o.instanceName);
 else if(z===800){
  assert(!o.components.length);
  o.typePath=panel.typePath;o.properties=K.jclone(panel.properties);
 }
}
assert.equal(omit.size,66);
bp.objects=bp.objects.filter(o=>!omit.has(o.instanceName)&&!omit.has(o.parentEntityName));
const poles=by("PowerPoleMk1"),lights=by("CeilingLight"),wire=by("PowerLine")[0];
assert.deepEqual(K.tr(poles[0]),[-5050,1900,0]);
poles[0].transform.translation.y=700;
const port=o=>bp.objects.find(p=>p.instanceName===o.instanceName+'.PowerConnection');
const socket=o=>K.add(K.tr(o),lights.includes(o)?[0,-600,-60]:[0,0,700]);
function span(e,a,b){
 const [from,to]=[a,b].map(socket);
 const w=e.properties.mWireInstances.values[0].properties;
 e.transform.translation=V(to);
 w.Locations[0].value=V(from);w.Locations[1].value=V(to);
 w.CachedRelativeLocations[0].value=V(K.sub(from,to));w.CachedRelativeLocations[1].value=V([0,0,0]);
 e.properties.mCachedLength.value=K.len(K.sub(to,from));
 assert(e.properties.mCachedLength.value<4500);
}
const main=by('PowerLine').find(o=>o.specialProperties.source.pathName===port(poles[0]).instanceName);
assert.equal(main.specialProperties.target.pathName,port(poles[1]).instanceName);
span(main,...poles);
const branch=[poles[0],...lights],added=[];
for(let i=1;i<branch.length;i++){
 const a=branch[i-1],b=branch[i],e=K.jclone(wire);
 e.instanceName=e.instanceName.replace(/\d+$/,String(1911100000+i));
 e.specialProperties.source=K.objRef(port(a).instanceName);
 e.specialProperties.target=K.objRef(port(b).instanceName);
 span(e,a,b);
 K.addWire(port(a),e.instanceName);K.addWire(port(b),e.instanceName);added.push(e);
}
bp.objects.splice(bp.objects.findIndex(o=>o.type!=='SaveEntity'),0,...added);
const signs=by('StandaloneWidgetSign_SmallVeryWide');
const labels=[['R2   COMPUTER   3.5/MIN','MN-101 + 102'],['ST-101  CABLE','28/MIN'],['ST-102  BOARDS','14/MIN'],['ST-103  PLASTIC','56/MIN'],['ST-104  COMPUTER','R1 / E1']];
assert.equal(signs.length,labels.length);
signs.forEach((s,i)=>s.properties.mPrefabTextElementSaveData.values.forEach((v,j)=>v.properties.Text.value=labels[i][j]));
const machines=by('ManufacturerMk1').map(o=>{
 const ref=o.properties.mCurrentRecipe.value.pathName;
 assert.equal(ref,refs.Recipe_Computer_C);
 assert(Math.abs(o.properties.mPendingPotential.value-.7)<1e-5);
 return ['Recipe_Computer_C',world(o)];
});
assert.equal(machines.length,2);
const core=issue('Core',bp.objects,origin,[13,5,3],'E1 roof only. West inlet at 689.5,-677. Two computer manufacturers at 70%.',
 {machines,bins:by('StorageContainerMk2').map(world),signs:signs.map(world),poles:poles.map(world),reused:65,glazing:by("Wall_Concrete_8x4_Window_01").length});
assert.equal(core.links.conveyorLinks,118);assert.equal(core.links.wires,14);
const fac=new K.Factory(1911400000);
const objs=[],path=[],members=[];
const start=[812,-684,158];
const base=load('../hm1-live/HUB-Mk2-ASSEMBLED');
const e=base.objects.find(o=>K.short(o.typePath)==='Build_Beam_C');
const beam={cls:'Build_Beam_C',entity:e,comps:base.objects.filter(c=>c.parentEntityName===e.instanceName)};
function add(t,p,q){
 const h=fac.clone(t,K.mul(K.sub(p,start),100),q);
 delete h.e.properties.mBuildTimeStamp;
 objs.push(...h.all);return h.e;
}
for(let i=0;i<6;i++){
 const kind=i===2?'Ramp':'Straight',p=[810+i*4,-700,i>2?160:158];
 add(lib.get('Build_Catwalk'+kind+'_C',kind==='Ramp'?['10412']:['11103']),p,K.quatYaw(0));
 path.push({kind,p,angle:0});
}
function girder(p,q){
 const d=K.sub(q,p),len=K.len(d);
 assert(len<32 && len>=.5);
 const up=Math.abs(d[2]/len)>.96?[0,1,0]:[0,0,1];
 add(beam,p,K.quatFromAxes(K.unit(d),K.unit(K.cross(up,K.unit(d))))).properties.mLength.value=len*100;
 members.push({p,q});
}
for(const y of [-701.45,-698.55]){
 const top=[[808,y,157.38],[816,y,157.38],[820,y,159.38],[832,y,159.38]];
 for(let j=1;j<top.length;j++)girder(top[j-1],top[j]);
 girder([808,y,155.38],[832,y,157.38]);
 for(let i=0;i<6;i++){
  const x=808+4*i,high=j=>j<=2?157.38:159.38,low=j=>155.38+j/3;
  girder([x,y,i%2?low(i):high(i)],[x+4,y,i%2?high(i+1):low(i+1)]);
 }
}
// Paired rails along the exposed roof perimeter with a 4 m crossing.
for(const [p,q,n] of [[[792,-703.6],[807.6,-703.6],4],[[807.6,-703.6],[807.6,-702],1],
  [[807.6,-698],[807.6,-664.4],8],[[807.6,-664.4],[792,-664.4],4]]){
 const pt=(i,z)=>[...p.map((x,j)=>x+(q[j]-x)*i/n),z];
 for(let i=0;i<=n;i++)if(!i||i!==n||q[0]===792||q[1]===-702)girder(pt(i,158),pt(i,159.2));
 for(const z of [158.6,159.2])for(let i=0;i<n;i+=4)girder(pt(i,z),pt(Math.min(i+4,n),z));
}
issue('Bridge',objs,start,[5,5,2],'Guarded east roof terrace to C2 west. Walk east up 2 m.',{path,members});
