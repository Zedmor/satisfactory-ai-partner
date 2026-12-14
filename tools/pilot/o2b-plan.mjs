// Publish installed O2B kit geometry, field pipeline traces and verified cable endpoints.
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {publishPlan} from '../viewer/publish-plan.mjs';

const run=fileURLToPath(new URL('../planner/runs/o2b/',import.meta.url));
const viewer=fileURLToPath(new URL('../viewer/runs/test/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(run+'commission/'+k+'.json'));
const a=read('installation-check'), d=read('trunk-design'), order=read('east-first');
assert(a.connected && a.trunk.lines.length===6 && a.checks.reduce((s,r)=>s+r.count,0)===279);
assert(order.eastPlastic.from.endsWith('_2146310950') && order.eastPlastic.to.endsWith('_2146484016'));
const {gameData}=loadGameData();
const bill=cost=>Object.fromEntries(Object.entries(cost).map(([k,v])=>[gameData.items[k].displayName,v]));
const bom=bill(a.initialCosts);
const labels=[],groups=[],pipes=[],belts=[],lifts=[],markers=[],list=[];
const vector=v=>[v.x,v.y,v.z],metres=v=>K.mul(vector(v),.01);
const add=K.add,sub=K.sub,mul=K.mul;
const teal='#36b8a7',steel='#708ca2',orange='#e49c49',yellow='#ffda72';
function box(label,at,size,q=K.quatYaw(0),color=steel,role='structure'){
 const key=label+'|'+size.join('x');
 let g=groups.find(t=>t.key===key);
 if(!g){g={key,label,shape:'box',cat:'plan',role,color,size,inst:[],info:[],pkg:[],n:0};groups.push(g);}
 g.inst.push(...at,q.x,q.y,q.z,q.w);g.info.push(label);g.pkg.push(0);g.n++;
}
function chord(label,u,v,width,color){
 const axis=K.unit(sub(v,u)),side=K.unit(K.cross(Math.abs(axis[2])>.99?[0,1,0]:[0,0,1],axis));
 box(label,mul(add(u,v),.5),[K.len(sub(v,u)),width,width],K.quatFromAxes(axis,side),color);
}
function path(line,pts){
 for(let i=1;i<pts.length;i++)line.push(...pts[i-1],...pts[i]);
}
const sizes={Build_OilRefinery_C:[10,20,31],Build_PipeStorageTank_C:[4,4,8],
 Build_StorageContainerMk2_C:[5,11,8],Build_GeneratorFuel_C:[20,20,26.6],Build_PowerPoleMk1_C:[.45,.45,7]};
fs.mkdirSync(run+'installed',{recursive:true});
for(const {part,count}of a.checks){
 const kit=read(part.toLowerCase()),{name,origin,yaw}=kit;
 const base=run+'commission/'+name;
 const bp=K.loadBlueprint(base+'.sbp',base+'.sbpcfg');
 const world=local=>add(origin,K.qrot(K.quatYaw(yaw),mul(local,.01)));
 const parts=bp.objects.filter(o=>o.transform);
 assert.equal(parts.length,count);
 for(const o of parts){
  const p=world(K.tr(o)),q=K.qmul(K.quatYaw(yaw),o.transform.rotation);
  const c=K.short(o.typePath),props=o.properties;
  const offset=t=>add(p,K.qrot(q,t));
  if(sizes[c]){
   const size=sizes[c];
   box(c.slice(6,-2),add(p,[0,0,size[2]/2]),size,q,c.includes('Generator')?teal:orange,'machine');
  }else if(c.startsWith('Build_Foundation')){
   box('Concrete',p,[8,8,c.includes('8x4')?4:1],q,'#697c8e');
  }else if(c==='Build_Beam_C'){
   const length=props.mLength.value/100;
   box('Steel',offset([length/2,0,0]),[length,.5,.5],q);
  }else if(c==='Build_PowerLine_C'){
   const [u,v]=props.mWireInstances.values[0].properties.Locations.map(t=>world(vector(t.value)));
   chord('Plant cable',u,v,.12,yellow);
  }else if(c.includes('ConveyorLift')){
   path(lifts,[p,offset(metres(props.mTopTransform.value.properties.Translation.value))]);
  }else if(props.mSplineData){
   const knots=props.mSplineData.values.map(t=>t.properties);
   const points=[offset(metres(knots[0].Location.value))];
   for(let i=1;i<knots.length;i++){
    const u=knots[i-1],v=knots[i];
    const [p0,p1,m0,m1]=[u.Location,v.Location,u.LeaveTangent,v.ArriveTangent].map(k=>metres(k.value));
    for(let j=1;j<=12;j++){
     const t=j/12,t2=t*t,t3=t*t2;
     points.push(offset(add(add(mul(p0,2*t3-3*t2+1),mul(p1,3*t2-2*t3)),add(mul(m0,t3-2*t2+t),mul(m1,t3-t2)))));
    }
   }
   path(c==='Build_Pipeline_C'?pipes:belts,points);
  }else{
   assert(c.includes('Junction')||c.includes('Merger'),c);
   box('Junction',p,[2,2,2],q,teal);
  }
 }
 for(const ext of ['.sbp','.sbpcfg']){
  const dst=run+'installed/'+name+ext;
  if(!fs.existsSync(dst))fs.symlinkSync('../commission/'+name+ext,dst);
  assert(fs.readFileSync(dst).equals(fs.readFileSync(base+ext)));
 }
 list.push({id:part,name,file:name+'.sbp',kind:part,sizeM:bp.header.dimensions?.map?.(n=>8*n)||
   ({Frame:[40,136,12],Process:[136,40,32],Riser:[8,8,16]})[part],
   placements:1,uses:[{site:'F-O2B',tiles:[part],placements:1}],bom:bill(kit.cost)});
}
const pump=metres(read('pump').receipt.position_cm);
box('Extractor 444',add(pump,[0,0,6]),[14,16,12],undefined,teal,'machine');
for(const k of ['leg-route1','leg-route2'])path(pipes,read(k).trace.map(metres));
for(const k of ['pump-lead','pump-span'])chord('Extractor cable',...read(k).sockets.map(metres),.16,yellow);
box('Corner',add(metres(read('corner').receipt.position_cm),[0,0,3.5]),[.45,.45,7]);
for(let i=1;i<=d.loc.length;i++){
 const p=metres(read('trunk-T'+i).result.position_cm);
 box('Tower T'+i,add(p,[0,0,14]),[3,3,28]);
 box('Crossarm',add(p,[0,0,27]),[2,10,1]);
 markers.push({pkg:0,kind:'node',socket:true,text:'T'+i,at:add(p,[0,0,31])});
}
for(const r of a.trunk.lines)chord('Grid feeder',...r.xyz,.32,yellow);
for(const g of groups)assert(g.inst.length===7*g.n && g.inst.every(Number.isFinite));
const power={text:'Circuit 3 • 178 MW maximum demand • 333 MW generation at design flow'};
const note='Installed at node 444. R3 takes the first 100–200 plastic per dispatch. No belt to R3. Line A remains on circuit 12.';
const drawings=['site-cad/O2B.png','site-cad/O2B-feeder.png','commission/O2B-duty.png','commission/O2B-plant.png','commission/O2B-towers.png'];
const site={id:'F-O2B',kind:'site',type:'oil',stage:'S1',title:'East polymer works',at:[1708,-864,18],
 what:'Design • 120 m³/min crude → 80 plastic/min',machines:8,tiles:3,powerMW:178,bom,
 footprint:{x0:1688,x1:1746,y0:-932,y1:-796,z:18},fieldNote:note,
 files:{drawings,dxf:['site-cad/O2B.dxf','site-cad/O2B-feeder.dxf'],blueprints:list.map(v=>'commission/'+v.file)}};
labels.push({pkg:0,text:'O2B   /   Installed',at:[1708,-864,59]});
const plan={name:'o2b',meta:{name:'O2B · East polymer works',tier:8,run:'o2b'},
 summary:{sites:1,links:0,powerLines:20,machines:8,tiles:3,handPlaced:17,power,gatesPass:true,
 gates:{'Installation and first dispatch':{pass:true,failed:[],warnings:[]}}},
 packages:[site],library:{dir:'installed',list},plannedUnlocks:[],
 stages:[{id:'S1',title:'East plant and feeder',packages:[site.id],sites:[site.id],why:note,delivers:[site.what],power,bom,cumulative:bom,tasks:[]}],
 bom:{total:bom,items:Object.keys(bom).length,note:'Actual charges including towers and field connections.'},
 checks:{ok:true,basis:'Saved actors and inventory receipts'},fieldChecks:[note,'Equipment envelopes and cable chords at issued poses. See live telemetry for actual rates.',a.save+' • '+a.sha256.slice(0,16)],
 siteDrawings:drawings.slice(0,2),extent:[1040,-953,1760,-776],center:[1708,-864,28],
 geometry:{groups,lines:{0:{pipes,belts,lifts,rails:[]}},links:[],markers,labels,tiles:[],outlines:[]}};
console.log(publishPlan(run,viewer,plan));
