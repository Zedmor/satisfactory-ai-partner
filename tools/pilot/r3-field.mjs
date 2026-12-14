// Hamburg R3: independent Mk.2 support and terrace access stamps. No live installation.
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
import * as K from '../planner/bp-kit.mjs';
import {ROOT,loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
const run=fileURLToPath(new URL('../planner/runs/r3/',import.meta.url));
const read=s=>JSON.parse(fs.readFileSync(run+s+'.json'));
const load=s=>K.loadBlueprint(run+s+'.sbp',run+s+'.sbpcfg');
const site=read('project').packages[0],survey=read('survey/field'),stairs=read('survey/steps');
assert(read('base-summary').pass);
assert.deepEqual(site.footprint,{x0:712,x1:792,y0:-704,y1:-672,z:176});
assert.equal(survey.roof.length,65);assert.equal(survey.deck.length,10);
assert([...survey.roof,...survey.deck].every(p=>p.hit&&p.kind==='AbstractInstanceManager'));
assert.equal(survey.air.length,160);assert.equal(stairs.walk.length,26);
assert([...survey.air,...survey.steel,...survey.west,...stairs.walk,...stairs.upper,...stairs.west].every(p=>!p.hit));
const socket=survey.feeder.PowerConnection;
assert(socket.free>0);
const route=[[socket.x/100,socket.y/100,socket.z/100],[683.5,-677,165],[692,-677,178],[713.5,-673,183]];
const field={route,blocks:[],stamps:[],manual:[],docks:site.docks};
const main='production/F-R3/',out=main+'field/',folder=run+out;
fs.mkdirSync(folder,{recursive:true});
const source=load(main+'bp/F-R3-Mk2-ASSEMBLED');
const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327','2475','2654']);
const base=load('../hm1-live/HUB-Mk2-ASSEMBLED');
const cls='Build_Beam_C',entity=base.objects.find(o=>K.short(o.typePath)===cls);
const beam={cls,entity,comps:base.objects.filter(o=>o.parentEntityName===entity.instanceName)};
const game=loadGameData().gameData,prices={...game.buildings};
if(!prices.Build_CatwalkRamp_C?.buildCost?.length)prices.Build_CatwalkRamp_C=prices.Build_CatwalkStraight_C;
const costs=bp=>Object.fromEntries(bp.header.itemCosts.map(([o,n])=>[game.items[K.short(o.pathName)].displayName,n]));
const fac=new K.Factory(1927300000);
let objects=[],blocks=[],origin;
function add(t,p,q){
 const h=fac.clone(t,K.mul(K.sub(p,origin),100),q);
 delete h.e.properties.mBuildTimeStamp;
 objects.push(...h.all);return h.e;
}
function bar(a,b,role='frame'){
 const d=K.sub(b,a),len=K.len(d),u=K.unit(d);
 assert(len>=.5&&len<32);
 const n=Math.abs(u[2])>.96?[0,1,0]:[0,0,1];
 const q=K.quatFromAxes(u,K.unit(K.cross(n,u)));
 add(beam,a,q).properties.mLength.value=len*100;
 blocks.push({a,b,role});
}
function issue(tag,dims,places){
 const name='HUB-R3-'+tag;
 const bp=K.makeBlueprint(source,name,objects,dims,'Hamburg R3 '+tag+' / field design / verify at site');
 bp.header.itemCosts=stampCost(objects,prices,lib);
 K.fixStructSizes(objects,bp.header.saveVersion);
 K.writeBlueprint(bp,folder,name);
 for(const ext of ['.sbp','.sbpcfg']){
   const target=run+'library/'+name+ext;
   if(!fs.existsSync(target))fs.symlinkSync('../'+out+name+ext,target);
   assert.equal(fs.realpathSync(target),folder+name+ext);
 }
 const copy=load(out+name),refs=K.checkReferences(copy.objects);
 assert.deepEqual(refs.errors,[]);assert.deepEqual(bp.header.itemCosts,copy.header.itemCosts);
 assert.equal(copy.objects.filter(o=>o.transform).length,blocks.length);
 for(const anchor of places){
   const offset=K.sub(anchor,origin);
   field.stamps.push({name,anchor,cost:costs(copy),file:out+name+'.sbp',count:blocks.length});
   for(const b of blocks)field.blocks.push({...b,a:K.add(b.a,offset),b:K.add(b.b,offset)});
 }
 objects=[];blocks=[];
}
// Two repeatable 40 x 32 m frames. Longitudinal braces stay outside
// both manufacturer envelopes. Roof underside +175, bearing +171.
origin=[732,-688,171];
const xs=[712.65,732,751.35],ys=[-703.35,-672.65];
for(const x of xs){
 for(const y of ys)bar([x,y,171],[x,y,174.7]);
 bar([x,ys[0],174.7],[x,ys[1],174.7]);
}
for(const y of ys)for(let i=0;i<2;i++){
 const l=xs[i],r=xs[i+1];
 bar([l,y,174.7],[r,y,174.7]);
 bar([l,y,171.4],[l+4,y,174.6]);bar([r,y,171.4],[r-4,y,174.6]);
}
issue('Bearing',[5,4,1],[origin,[772,-688,171]]);
// East terrace. 5 ramps south, a two-panel landing, then 4 ramps north.
// Panels record the centreline at the actual walking elevation.
origin=[798,-686,158];
function panel(a,b){
 const d=K.sub(b,a),r=d[2]===2,ang=Math.atan2(d[1],d[0])*180/Math.PI;
 assert(Math.hypot(d[0],d[1])===4&&(d[2]===0||r));
 add(lib.get('Build_Catwalk'+(r?'Ramp':'Straight')+'_C',r?['10412']:['11103']),
  [(a[0]+b[0])/2,(a[1]+b[1])/2,a[2]],K.quatYaw(ang));
 blocks.push({a,b,role:r?'stair':'landing'});
}
function rail(a,b){
 const up=(p,h)=>K.add(p,[0,0,h]);
 for(const h of [.58,1.16])bar(up(a,h),up(b,h),'rack');
 const n=Math.ceil(K.len(K.sub(b,a))/5);
 for(let i=0;i<=n;i++){
  const p=K.add(a,K.mul(K.sub(b,a),i/n));
  if(!blocks.some(r=>r.role==='rack'&&K.len(K.sub(r.a,p))<.02))bar(p,up(p,1.16),'rack');
 }
}
for(const [x,y,z,d,n]of [[802,-698,158,1,5],[798,-678,168,-1,4]]){
 for(let i=0;i<n;i++)panel([x,y+4*d*i,z+2*i],[x,y+4*d*(i+1),z+2*i+2]);
 for(const k of [-1.85,1.85]){
  rail([x+k,y,z],[x+k,y+n*4*d,z+2*n]);
  bar([x+k,y+(z===158?d:0),z===158?158.1:z-.4],[x+k,y+n*4*d,z+2*n-.4]);
 }
}
for(const x of [798,802])panel([x,-678,168],[x,-674,168]);
for(const y of [-694,-698])panel([798,y,176],[798,y-4,176]);
panel([796,-700,176],[792,-700,176]);
rail([796.15,-678,168],[796.15,-674.15,168]);rail([803.85,-678,168],[803.85,-674.15,168]);
rail([796.15,-674.15,168],[803.85,-674.15,168]);
rail([799.85,-694,176],[799.85,-701.85,176]);rail([796.15,-694,176],[796.15,-698,176]);
for(const y of [-701.85,-698])rail([792.3,y,176],[y===-698?796.15:799.85,y,176]);
for(const [x,y,z]of [[796.35,-675,168],[803.65,-675,168],[796.35,-697,176],[799.65,-697,176]]){
 bar([x,y,158],[x,y,z-.4]);
}
for(const [x,y,l]of [[796.35,-675,803.65],[796.35,-697,799.65]]){
 const z=y===-675?167.6:175.6;
 bar([x,y,z],[l,y,z]);bar([x,y,158.4],[l,y,z]);
}
issue('Access',[2,4,5],[origin]);
const manifest=read(main+'bp/manifest');
for(const t of manifest.tiles){
 const anchor=K.add([712,-704,176],t.originBuildingM);
 const bp=load(main+'bp/'+t.files.sbp.slice(0,-4));
 assert(bp.header.itemCosts.length>0);
 field.stamps.push({name:t.blueprintName,anchor,cost:costs(bp),file:main+'bp/'+t.files.sbp,count:bp.objects.filter(v=>v.transform).length});
}
const point=o=>K.add(site.at,K.mul(K.tr(o),.01));
const ofKind=k=>source.objects.filter(o=>K.short(o.typePath)==='Build_'+k+'_C'&&o.transform);
field.machines=ofKind('AssemblerMk1').map(o=>({at:point(o),clock:o.properties.mPendingPotential.value,recipe:K.short(o.properties.mCurrentRecipe.value.pathName)}));
assert.equal(field.machines.length,3);
assert(field.machines.every(o=>o.recipe==='Recipe_CircuitBoard_C'&&Math.abs(o.clock-8/9)<.0001));
field.bins=ofKind('StorageContainerMk2').map(point);
field.gates=ofKind('Wall_Concrete_Gate_8x4').map(point);
assert(field.gates.some(p=>p.join()==='792,-700,176'));
assert(ofKind('PowerPoleMk1').some(o=>K.add(point(o),[0,0,7]).join()===route.at(-1).join()));
field.manual=['Guard four unused door openings before access.','Fit west shelf and two poles. Check wall penetrations and cable sag before connection.','Complete local conveyor and wire couplings. Verify all three clocks.'];
field.stamps.push(field.stamps.splice(2,1)[0]); // access after the floor and roof
const supply=read("survey/supply");
field.date=new Date(supply.time*1000).toISOString();
field.budget=read("project").summary.power.requiredMW;
field.spare=Math.round(supply.grid.PowerCapacity-supply.grid.PowerConsumed);
field.peakGap=Math.round(supply.grid.PowerCapacity-supply.grid.PowerMaxConsumed);
field.powerBom={Concrete:7,Wire:6,"Iron Rod":2,Cable:route.slice(1).reduce((n,b,i)=>n+Math.ceil(K.len(K.sub(b,route[i]))/20),0)};
field.extra={"Steel Beam":276,"Iron Plate":14,"Iron Rod":28};
const all=(parts)=>{const result={};for(const map of parts)for(const [k,n]of Object.entries(map))result[k]=(result[k]||0)+n;return result;};
assert.deepEqual(field.extra,all(field.stamps.filter(v=>v.name.startsWith('HUB-R3')).map(v=>v.cost)));
assert.deepEqual(read("project").library.bom,all(field.stamps.filter(v=>!v.name.startsWith('HUB-R3')).map(v=>v.cost)));
field.total=all([site.bom,field.extra,field.powerBom]);
field.short=Object.fromEntries(Object.entries(field.total).filter(([k,n])=>(supply.stock[k]||0)<n).map(([k,n])=>[k,n-(supply.stock[k]||0)]));
field.note='Proposed R2 rooftop. Seven placements with five Mk.2 designs. Includes estimated shelf, poles, cable and local joins. Door guards and final facade work need field pricing. Hold for site checks and material supply.';
fs.writeFileSync(run+'field.json' ,JSON.stringify(field,null,1)+'\n');
console.log(field.stamps.map(t=>[t.name,t.count,t.cost]),field.machines);
