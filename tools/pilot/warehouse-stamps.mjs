import * as K from '../planner/bp-kit.mjs';
import {loadGameData, ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
const [source,out]=process.argv.slice(2);
const lib=new K.TemplateLib(path.join(ROOT,'downloads'),['10013','10327','2475','2654','4047']);
const fac=new K.Factory(1987000000);
const gd=loadGameData().gameData;
const f=path.join(source,'HUB-Mk2-ASSEMBLED');
const base=K.loadBlueprint(f+'.sbp',f+'.sbpcfg','HUB-Mk2-ASSEMBLED');
const cls=o=>K.short(o.typePath);
const slab=base.objects.find(o=>cls(o)==='Build_Foundation_Concrete_8x1_C');
const foundation=(x,y,z)=>fac.clone({cls:cls(slab),entity:slab,comps:[]},[x,y,z-50]);
const pole=(x,y,z)=>fac.clone(lib.get('Build_PowerPoleMk1_C',['10013']),[x,y,z]);
function issue(name,objs,dims,description){
 const bp=K.makeBlueprint(base,name,objs,dims,description);
 bp.header.itemCosts=stampCost(bp.objects,gd.buildings,lib);
 // Price the network using in-game dismantle measurement for the same backbone plus one beam per branch.
 if (name==='HUB-Sort-B2') {
   const charge=bp.header.itemCosts.find(([ref])=>K.short(ref.pathName)==='Desc_SteelPlateReinforced_C');
   assert(charge[1]===741);
   charge[1]=754+48;
 }
 K.fixStructSizes(bp.objects,bp.header.saveVersion);
 fs.mkdirSync(out,{recursive:true});
 const w=K.writeBlueprint(bp,out,name);
 const copy=K.loadBlueprint(w.sbp,w.cfg,name);
 assert.equal(copy.objects.length,bp.objects.length);
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 const ids=new Set(copy.objects.map(o=>o.instanceName));
 assert.equal(ids.size,copy.objects.length);
 function refs(v){if(v&&typeof v==='object'){
   if(v.pathName?.startsWith(K.PFX))assert(v.pathName===K.PFX+'BuildableSubsystem'||ids.has(v.pathName)||v.pathName.startsWith(K.RAIL_SUBSYSTEM+'.'),v.pathName);
   for(let t of Object.values(v))refs(t);
 }}
 refs(copy.objects);
 const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
 console.log(name,objs.length,JSON.stringify(cost));
}
issue('HUB-Feed-01',[...foundation(0,0,100).all,...pole(0,0,100).all],[1,1,1],'HM-1 incoming power and stair approach. Slab top 1m above anchor.');

const layout=JSON.parse(fs.readFileSync(JSON.parse(fs.readFileSync(path.join(source,'manifest.json'))).layout));
const all=base.objects.filter(K.isEntity);
const grouped=entities=> {
 const ids=new Set(entities.flatMap(o=>[o.instanceName,...o.components.map(k=>k.pathName)]));
 return base.objects.filter(o=>ids.has(o.instanceName));
};
const under=[];
const pier=lib.get('Build_Foundation_Concrete_8x4_C',['10412']);
const levels=JSON.parse(fs.readFileSync(path.join(source,'pier-heights.json')));
// World space relative to the foundation grid. Bottom of the floor slab = 135m.
for(const [x,y,z] of levels){
 const cx=(x-1012)*100,cy=(y+844)*100;
 for(let top=135;top>z-.5;top-=4){
  const q=fac.clone(pier,[cx,cy,(top-2-107)*100]);
  delete q.e.properties.mBuildTimeStamp;
  under.push(...q.all);
 }
}
issue('HUB-Piers',under,[5,21,4],'HM-1 piers to underside of Level 0 at 135m. Anchor 1012 -844 107 yaw 0.');
const deck=all.filter(o=>cls(o)===cls(slab));
// Also handle a pre-calibration assembled input. The +X side of a T is
// closed. Keep both lanes open to each other and open the apron at L0.
const stairs=all.filter(o=>/Catwalk|Railing/.test(cls(o))).filter(o=>
 !(cls(o)==='Build_Railing_01_C'&&K.tr(o).join(',')==='-7800,-800,0'));
for(const t of stairs.filter(o=>cls(o)==='Build_CatwalkT_C')){
 const [,y]=K.tr(t);
 assert(y===-1000||y===-200,'Unexpected tower footprint');
 t.transform.rotation=K.quatYaw(y===-1000?-90:90);
}
const ground=grouped(deck.filter(o=>K.tr(o)[2]<0));
for(let x of [1004,1012,1020,1028])ground.push(...foundation(-8000,(x-1012)*100,0).all);
issue('HUB-Transfer',ground,[21,5,4],'HM-1 transfer slab and arrival landing at 136m. Anchor 1012 -844 136 yaw -90.');
issue('HUB-Decks',grouped([...deck.filter(o=>K.tr(o)[2]>0&&K.tr(o)[2]<3000),...stairs]),[21,5,5],'HM-1 storage floor decks and tower. Anchor 1012 -844 136 yaw -90.');
const shell=all.filter(o=>/Wall|Pillar|Beam|WidgetSign/.test(cls(o))||(cls(o)===cls(slab)&&K.tr(o)[2]>3000))
 .filter(o=>!(cls(o)==='Build_PillarBase_C'&&K.tr(o)[0]===-7600&&[-1200,-400].includes(K.tr(o)[1])));

const network=all.filter(o=>/StorageContainer|Conveyor|Passthrough/.test(cls(o)));
const objects=new Map(base.objects.map(o=>[o.instanceName,o]));
function handle(o){
 const comps=o.components.map(r=>objects.get(r.pathName));
 return {e:o,cls:cls(o),entity:o,comps,c:Object.fromEntries(comps.map(t=>[K.short(t.instanceName),t]))};
}
// A smart splitter will not release items to an empty belt <=120 cm.
// Keep endpoints on the actual connectors, including the output bends when a bin is moved.
function partner(e,key){
 const ref=handle(e).c[key].properties.mConnectedComponent.value.pathName;
 return objects.get(ref.slice(0,ref.lastIndexOf('.')));
}
function shift(e,delta){
 const r=K.add(K.tr(e),delta); e.transform.translation={x:r[0],y:r[1],z:r[2]};
}
function moveEnd(belt,end,delta){
 const nodes=belt.properties.mSplineData.values.map(t=>t.properties);
 const v=([x,y,z])=>({x,y,z});
 if(!end){
  shift(belt,delta);
  for(let node of nodes.slice(1))node.Location.value=v(K.sub(Object.values(node.Location.value),delta));
 }else nodes.at(-1).Location.value=v(K.add(Object.values(nodes.at(-1).Location.value),delta));
 const [q,r]=end?nodes.slice(-2):nodes.slice(0,2);
 const d=K.sub(Object.values(r.Location.value),Object.values(q.Location.value));
 assert(K.len(d)>=50);
 q.LeaveTangent.value=v(K.mul(d,.5));r.ArriveTangent.value=v(K.mul(d,.5));
}
const m4=network.find(o=>cls(o)==='Build_ConveyorBeltMk4_C');
const upgrades=new Map();
for (const t of network.filter(o=>cls(o).includes('StorageContainer'))){
 const dir=Math.sign(-K.tr(t)[1]),delta=[0,dir*50,0];
 const belt=partner(t,'Input1');
 assert(cls(belt)==='Build_ConveyorBeltMk1_C');
 shift(t,delta);
 moveEnd(belt,true,delta); moveEnd(partner(t,'Output2'),false,delta);
 belt.typePath=m4.typePath;
 belt.properties.mBuiltWithRecipe=K.jclone(m4.properties.mBuiltWithRecipe);
 upgrades.set(belt.instanceName,belt.instanceName.replace('BeltMk1','BeltMk4'));
}
for(const node of network.filter(o=>cls(o).includes('SplitterSmart')&&Math.abs(K.tr(o)[1])===450)){
 const delta=[50,0,0];
 shift(node,delta);
 moveEnd(partner(node,'Input1'),true,delta);
 moveEnd(partner(node,'Output1'),false,delta);
}
const short=network.find(o=>cls(o).includes('ConveyorBelt')&&K.len(K.sub(K.tr(o),[-3800,0,800]))<.1);
moveEnd(short,true,[50,0,0]);
moveEnd(partner(short,'ConveyorAny1'),false,[50,0,0]);
for(const e of network.filter(o=>cls(o).includes('ConveyorBelt'))){
 const a=e.properties.mSplineData.values;
 if(a.length===2)assert(K.len(Object.values(a[1].properties.Location.value))>120,e.instanceName);
}
const filters=[];
const refs=JSON.parse(fs.readFileSync(path.join(source,'item-paths.json')));
for(const floor of layout.floors)for(const n of floor.nodes.filter(n=>n.role==='sorter'&&n.filter)){
 const [x,y,z]=[(n.x-76)*100,(n.y-20)*100,(floor.ffl+n.z)*100];
 const sorter=network.find(o=>cls(o).includes('SplitterSmart')&&K.len(K.sub(K.tr(o),[x,y,z]))<.01);
 const h=handle(sorter);
 assert(h.c.Output2.properties.mConnectedComponent&&!h.c.Output3.properties.mConnectedComponent);
 const key=Object.values({...gd.items,...gd.resources}).find(t=>t.displayName===n.filter)?.className;
 const ref=refs[key];
 assert(ref?.startsWith('/Game/FactoryGame/Resource/')&&K.short(ref)===key,n.filter);
 const rules=sorter.properties.mSortRules.values.map(t=>t.properties);
 assert(rules[0].ItemClass.value.pathName.endsWith('.Desc_Overflow_C'));
 // Only the inward branch has a belt. Set both sides so mirrored bays are equivalent.
 for(let r of rules)if(r.OutputIndex.value!==0)r.ItemClass.value.pathName=ref;
 filters.push({bay:n.machine,item:n.filter,x:1012+y/100,y:-844-x/100,z:136+z/100});
}
assert.equal(filters.length,42);
fs.writeFileSync(path.join(out,'sorters.json'),JSON.stringify(filters,null,1));
function clone(o,at,yaw=0) {
 const h=fac.clone(handle(o),at,K.quatYaw(yaw));K.emptyInventories(h);
 return h;
}
function straight(template,a,b){
 const h=clone(template,a);
 const v=([x,y,z])=>({x,y,z});
 const [p,q]=h.e.properties.mSplineData.values.map(i=>i.properties);
 const delta=K.sub(b,a),u=K.unit(delta);
 p.Location.value=v([0,0,0]);p.ArriveTangent.value=v(u);p.LeaveTangent.value=v(K.mul(delta,.5));
 q.Location.value=v(delta);q.ArriveTangent.value=v(K.mul(delta,.5));q.LeaveTangent.value=v(u);
 return h;
}
const recv=clone(network.find(o=>cls(o).includes('StorageContainer')),[-8400,1200,0],-90);
const intake=handle(network.find(o=>K.len(K.sub(K.tr(o),[-7550,1200,500]))<.1&&cls(o).includes('ConveyorBelt')));
const mk4=network.find(o=>cls(o)==='Build_ConveyorBeltMk4_C'&&o.properties.mSplineData.values.length===2);
const link=straight(mk4,[-7800,1200,500],[-7550,1200,500]);
K.connect(recv,'Output2',link,'ConveyorAny0');K.connect(link,'ConveyorAny1',intake,'ConveyorAny0');
const lines=[...grouped(network),...recv.all,...link.all];
for(const o of lines){
 for(const v of o.properties?.mInventoryStacks?.values??[])assert(!v.properties?.NumItems?.value);
 const ref=o.properties?.mConnectedComponent?.value?.pathName;
 if(ref)assert.equal(lines.find(k=>k.instanceName===ref).properties.mConnectedComponent.value.pathName,o.instanceName);
}
function rename(v){
 if(!v||typeof v!=='object')return;
 for(const [k,b] of Object.entries(v)){
  if(typeof b==='string'&&b.startsWith(K.PFX)&&b.includes('BeltMk1_C_')&&upgrades.has(b.split('.').slice(0,2).join('.')))v[k]=b.replace('BeltMk1','BeltMk4');
  else if(typeof b==='object')rename(b);
 }
}
rename(lines);
issue('HUB-Sort-B2',lines,[23,5,5],'HM-1 integrated sort line. 21 products, 2 expansion bays, 1 recovery bay. Feed at 1024 -760. Anchor 1012 -840 136 yaw -90.');

const cover=K.jclone(grouped(shell));
for(const o of cover.filter(K.isEntity)){
 shift(o,[-400,cls(o).includes('WidgetSign')?-Math.sign(K.tr(o)[1])*50:0,0]);
}
issue('HUB-Envelope',cover,[21,6,5],'HM-1 glazing, roof, cladding and signs centred on the production footprint. Anchor 1012 -848 136 yaw -90.');
const arrival=[];
for(const x of [-400,400]){
 arrival.push(...foundation(x,0,800).all);
 for(let top=700;top>=300;top-=400)arrival.push(...fac.clone(pier,[x,0,top-200]).all);
}
issue('HUB-Apron',arrival,[2,1,2],'Receiving dock. Anchor 1024 -756 128 yaw 0.');

// Live power route. Keep feeder and ceiling lights in one electrical network with serialized wire endpoints.
const power=[];
const vector=([x,y,z])=>({x,y,z});
function cable(a,b) {
 const {p:from,comp:first}=a,{p:to,comp:second}=b;
 assert(K.len(K.sub(to,from))<9800);
 const h=fac.clone(lib.get('Build_PowerLine_C',['10013']),to);
 delete h.e.properties.mBuildTimeStamp;
 h.e.specialProperties.source=K.objRef(first.instanceName);
 h.e.specialProperties.target=K.objRef(second.instanceName);
 const w=h.e.properties.mWireInstances.values[0].properties;
 w.Locations[0].value=vector(from);w.Locations[1].value=vector(to);
 w.CachedRelativeLocations[0].value=vector(K.sub(from,to));
 w.CachedRelativeLocations[1].value=vector([0,0,0]);
 h.e.properties.mCachedLength.value=K.len(K.sub(to,from));
 K.addWire(first,h.e.instanceName); K.addWire(second,h.e.instanceName);
 power.push(...h.all);
}
let last;
function chain(h,offset) {
 const comp=h.c[K.powerComp(h)??'PowerConnection'];
 assert(comp);
 const point={p:K.add(K.tr(h.e),[0,0,offset]),comp};
 if(last)cable(last,point);
 last=point;
 power.push(...h.all);
}
const local=([x,y,z])=>[(x-896)*100,(y+864)*100,(z-92)*100];
for(const [x,y,z,count] of [[780,-948,98,1],[836,-948,116,4],[900,-948,124,2],[964,-948,132,2],[1012,-932,136,3]]){
 const xyz=local([x,y,z]);
 for(let i=0;i<count;i++){
  const h=fac.clone(pier,K.sub(xyz,[0,0,200+400*i]));
  delete h.e.properties.mBuildTimeStamp;
  power.push(...h.all);
 }
 chain(pole(...xyz),700);
}
for(let level=0;level<3;level++){
 const lights=all.filter(o=>cls(o)==='Build_CeilingLight_C'&&K.tr(o)[2]===(11+12*level)*100)
  .sort((a,b)=>(K.tr(b)[0]-K.tr(a)[0])*(level===1?-1:1));
 assert.equal(lights.length,8);
 for(const e of lights){
  const [x,y,z]=K.tr(e);
  chain(clone(e,local([1012+y/100,-844-x/100,136+z/100]),-90),0);
 }
}
issue('HUB-Lighting',power,[31,23,11],'HM-1 north feeder and 24 wired lights. Anchor 897 -862 92 yaw 0.');

// F1 dock to HM-1. The final connection is made against the game's real free upper inlet.
const freight=[];
const route=[
 [740,-944,107],[740,-948,107],[743,-954,109],[756,-967,114],
 [768,-978,118],[776,-981,120],[792,-978,125],[805,-969,130],
 [812,-957,133],[833,-919,134],[855,-880,134],[878,-839,134],
 [895,-809,134],[913,-777,134],[922,-760,135],[930,-752,136],[941,-750,137],
 [981,-747,140],[1015,-746,141],[1024,-751,141],[1024,-756,141]];
const supports=[[768,-978,118,100],[805,-969,130,85],[833,-919,134,97],[855,-880,134,99],[878,-839,134,105],[913,-777,134,108],[941,-750,137,103],[981,-747,140,105],[1015,-746,141,131]];
const co=([x,y,z])=>[(x-880)*100,(y+864)*100,(z-80)*100];
function column(x,y,top,bottom){
 for(let z=top;z>bottom;z-=4){
  const h=fac.clone(pier,co([x,y,z-2]));delete h.e.properties.mBuildTimeStamp;
  freight.push(...h.all);
 }
}
for(const [x,y,z,g] of supports)column(x,y,z-1,g);
column(732,-944,101,93);
for(let x of [732,740])for(let y of [-944,-936])freight.push(...foundation(...co([x,y,102])).all);
const station=clone(network.find(o=>cls(o).includes('StorageContainer')),co([740,-940,102]),180);
freight.push(...station.all);
let prior=station;
const tpl3=lib.get('Build_ConveyorBeltMk3_C',['10013'],o=>o.properties.mSplineData.values.length===2);
const pts=route.map(co);
const tangent=pts.map((p,i)=>i===0||i===pts.length-1?[0,-1,0]:K.unit(K.add(K.unit(K.sub(p,pts[i-1])),K.unit(K.sub(pts[i+1],p)))));
let length=0;
for(let i=1;i<pts.length;i++){
 const a=pts[i-1],b=pts[i],d=K.sub(b,a),len=K.len(d);
 assert(len<5000&&len>200);
 const h=fac.clone(tpl3,a);
 delete h.e.properties.mBuildTimeStamp;
 const [q,r]=h.e.properties.mSplineData.values.map(t=>t.properties);
 q.Location.value=vector([0,0,0]);r.Location.value=vector(d);
 q.ArriveTangent.value=vector(tangent[i-1]);r.LeaveTangent.value=vector(tangent[i]);
 q.LeaveTangent.value=vector(K.mul(tangent[i-1],len));r.ArriveTangent.value=vector(K.mul(tangent[i],len));
 K.connect(prior,i===1?'Output2':'ConveyorAny1',h,'ConveyorAny0');
 freight.push(...h.all);prior=h;
 length+=len/100;
}
console.log('F1 belt chord length',length);
issue('HUB-F1',freight,[39,32,9],'F1 freight viaduct with receiving buffer at 740 -940. Check inlet at 1024 -756 141 before building.');
fs.writeFileSync(path.join(out,'collector.json'),JSON.stringify({route,supports,length},null,1));
