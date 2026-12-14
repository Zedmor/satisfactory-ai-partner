// Hamburg retrofit. Source the faces and anchors from the commissioned shell.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
const root=fileURLToPath(new URL('../planner/runs/hm1-live/',import.meta.url));
const out=path.join(root,'displays');
fs.mkdirSync(out,{recursive:true});
const read=name=>JSON.parse(fs.readFileSync(path.join(root,name)));
const gd=loadGameData().gameData;
const shell=K.loadBlueprint(...['sbp','sbpcfg'].map(s=>root+'issued/HUB-Envelope.'+s));
const cls=o=>K.short(o.typePath);
const wall=shell.objects.find(o=>cls(o)==='Build_Wall_Concrete_8x4_C'&&K.tr(o)[0]===-8000);
const signs=shell.objects.filter(o=>cls(o)==='Build_StandaloneWidgetSign_SmallVeryWide_C');
assert.equal(signs.length,24);
const factory=new K.Factory(1917200000);
const anchor=[1012,-836,148],objects=[],faces=[],lamps=[],bays=[];
import {filters} from './hub-filters.mjs';
const raw=read('warehouse.json'),sort=filters(path.join(root,'issued'));
const xyz=p=>K.mul(K.sub(p,anchor),100).map(Math.round);
function clone(o,p,yaw) {
 assert.equal(o.components.length,0);
 const h=factory.clone({cls:cls(o),entity:o,comps:[]},xyz(p),K.quatYaw(yaw));
 delete h.e.properties.mBuildTimeStamp;
 objects.push(h.e);return h.e;
}
function face(p,yaw,key,text,template=signs[0]){
 const s=clone(template,p,yaw),v=s.properties;
 for(const a of v.mPrefabTextElementSaveData.values)a.properties.Text.value=a.properties.ElementName.value==='Name'?text:'HM1 '+key;
 v.mEmissive.value=1;
 v.mBackgroundColor.value={r:.004,g:.012,b:.021,a:1};
 v.mForegroundColor.value={r:.45,g:.88,b:1,a:1};
 faces.push({key,p,yaw});
}
for(const o of signs){
 const [x,y,z]=K.tr(o);
 const p=[1012+y/100,-848-x/100,148+Math.round((z-1900)/1200)*12+3.21];
 const {Name,Label}=Object.fromEntries(o.properties.mPrefabTextElementSaveData.values.map(e=>[e.properties.ElementName.value,e.properties.Text.value]));
 const k=Name.slice(-4),yaw=y<0?-90:90;
 assert.equal(p[2],136+z/100-3.79);
 const pair=sort.filter(s=>s.bay.startsWith(Name));
 const item=pair[0]?.item??Label;
 const line=raw.lines.find(l=>gd.items[l.item]?.displayName===item);
 const short=({'Reinforced Iron Plate':'REINF PLATE','Encased Industrial Beam':'ENCASED BEAM','Alclad Aluminum Sheet':'ALCLAD SHEET','Aluminum Casing':'AL CASING','Copper Ingot':'CU INGOT','Modular Frame':'MOD FRAME'})[item]??item.toUpperCase();
 bays.push({key:k,item,short:item==='Heavy Modular Frame'?'HEAVY FRAME':short,code:line?.item,bins:line?.bins,target:line?.target});
 faces.push({key:'top'+k,p:[p[0],p[1],136+z/100],yaw});
 face(p,yaw,k,k+'  '+short,o);
}
assert.equal(bays.filter(b=>b.target).length,18+(sort.length-42)/2+Number(sort.some(t=>t.item==="Screws")));
// The train fills these bays via physical belts, never via the stack collector.
if(fs.existsSync(path.join(root,'../l2-live/hm-return-joints.json'))){
 const saved=read('displays/as-built.json');
 const joints=read('../l2-live/hm-return-joints.json');
 assert(joints['hm-return'].connected && joints['hm-receipt'].connected);
 for(const [key,code] of [['1A01','Desc_AluminumCasing_C'],['1A03','Desc_AluminumPlate_C']]){
  const bay=bays.find(b=>b.key===key);
  const item=gd.items[code];
  assert.equal(bay.item,item.displayName);
  const bins=saved.rows.filter(r=>r.type==='bin' && r.key===key && r.item===bay.item).map(r=>r.id);
  assert.equal(new Set(bins).size,2);
  assert.equal(item.stackSize,200);
  const extra=(raw.orders||[]).reduce((n,o)=>n+(o.items[bay.item]??0),0);
  Object.assign(bay,{code,bins,target:item.stackSize+extra,source:'L2'});
 }
}
for(const level of [1,2]){
 const x=level===1?1020:1014,y=-776,z=136+12*level;
 clone(wall,[x,y,z],90);
 for(const dir of level===1?[1,-1]:[1]){
  // South-facing boards seen from stairs. Looking north, W is to the left.
  for(const side of [-1,1])for(let row=0;row<=6;row++){
   const code=side<0?'A':'B';
   const k=level+code+'0'+row;
   const key=dir===-1?'P'+code+row:'D'+k;
   const text=dir===-1?'P1   /   SUPPLY':row===0?'L'+level+'   /   '+(side<0?'WEST   A':'EAST   B'):k+'   '+bays.find(b=>b.key===k).short;
   face([x+2.02*side*dir,y+.18*dir,z+3.65-.55*row],dir>0?0:180,key,text);
  }
 }
 for(const side of [-1,1])lamps.push({key:level+(side===-1?'A':'B'),p:[x+4.55*side,y,z+2]});
}
const panelCount=objects.length;
const desc=read('item-paths.json');
const templates={loaded:['shell'],bps:{shell}};
function issue(name,objs,manual){
 if(process.argv.includes('--config-only'))return;
 const bp=K.makeBlueprint(shell,name,objs,[5,18,3],'HM-1 / '+name+' / anchor '+(name==='HUB-Boards'?1015:1012)+' -836 148 / yaw 0');
 bp.header.itemCosts=manual??stampCost(objs,gd.buildings,templates);
 K.fixStructSizes(bp.objects,bp.header.saveVersion);
 const written=K.writeBlueprint(bp,out,name);
 const copy=K.loadBlueprint(written.sbp,written.cfg,name);
 assert.equal(copy.objects.length,objs.length);
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
 console.log(name,objs.length,copy.header.itemCosts.map(([ref,n])=>[K.short(ref.pathName),n]));
}
assert.equal(panelCount,68);
assert.equal(new Set(faces.map(f=>f.p.join(','))).size,90);
issue('HUB-Boards',objects);
for(const {p} of lamps){
 const folder='/FicsItNetworks/Buildings/Components/IndicatorPole/';
 const t=K.jclone(signs[0]);
 t.typePath=folder+'Build_IndicatorPole.Build_IndicatorPole_C';
 t.properties={mBuiltWithRecipe:K.objProp('mBuiltWithRecipe',folder+'Recipe_IndicatorPole.Recipe_IndicatorPole_C'),
 Height:{type:'IntProperty',name:'Height',propertyTagType:{name:'IntProperty',children:[]},value:2}};
 clone(t,p,0);
}
// FINIndicatorPoleHolo charges six base units + one per metre. 3 rods and 1 cable per unit.
issue('HUB-Beacons',objects.slice(panelCount),['Desc_Cable_C','Desc_IronRod_C'].map((k,i)=>[K.objRef(desc[k]),lamps.length*8*(i?3:1)]));
const bill=read('../l2-live/issued.json')['HUB-P1-Works'].cost;
// Show combined shortages in payment order. Use only the unassigned
// directory rows. Physical address signs and inventory targets stay intact.
const due=new Map(),orders=[];
for(const order of raw.orders??[]){
 const slot={'Schematic_7-5_C':['CTRL','2B02'],'Schematic_7-2_C':['MK5','2B03']}[order.id];
 if(!slot)continue;
 const [label,key]=slot;
 if(bays.find(b=>b.key===key)?.short!=='SPARE')continue;
 const requirements=Object.entries(order.items).map(([name,n])=>{
  const bay=bays.find(b=>b.item===name);
  assert(bay?.code && Number.isInteger(n) && n>0,name);
  due.set(name,(due.get(name)??0)+n);
  return {code:bay.code,qty:due.get(name)};
 });
 orders.push({label,key,requirements});
}
const plan={session:raw.session,anchor,bays,faces,lamps,bill,orders,
 placements:{'HUB-Beacons':[1012,-836,148,0],'HUB-Boards':[1015,-836,148,0]}};
assert.equal(Object.keys(bill).length,15);
fs.writeFileSync(path.join(out,'displays.json'),JSON.stringify(plan,null,1)+'\n');
