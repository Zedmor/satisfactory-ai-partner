// Rebuild the C8 field model from the four paid stamps, the live sockets and the save.
import {publishPlan} from '../viewer/publish-plan.mjs';
import {root} from './c8-issue.mjs';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const read=n=>JSON.parse(fs.readFileSync(root+'commission/'+n+'.json'));
const proof=read('asbuilt'),axis=read('axis');
const name='c8-accelerator',groups=[],links=[],markers=[],belts=[];
const counts={},total={};
const names={Cement:'Concrete',SteelPlate:'Steel Beam',Wire:'Wire',IronRod:'Iron Rod',IronPlate:'Iron Plate',
 SteelPipe:'Steel Pipe',MotorLightweight:'Turbo Motor',ComputerSuper:'Supercomputer',CoolingSystem:'Cooling System',
 ModularFrameFused:'Fused Modular Frame',HighSpeedWire:'Quickwire',Cable:'Cable'};
function charge(cost){
 for(const [k,n]of Object.entries(cost)){
  const item=names[k.slice(5,-2)];assert(item,k);
  total[item]=(total[item]||0)+n;counts[k]=(counts[k]||0)+n;
 }
}
function box(label,role,color,size,c,q=[0,0,0,1]){
 const key=label+'|'+size.map(n=>n.toFixed(2)).join('x');
 let g=groups.find(v=>v.key===key);
 if(!g){g={key,label,cat:'plan',role,part:role==='column'?'structure':null,color,shape:'box',size,inst:[],info:[],pkg:[],n:0};groups.push(g)}
 g.n++;g.inst.push(...c,...q);g.info.push(label);g.pkg.push(0);
}
const kits=['Bents','Deck','Feed','Dispatch'].map(read);
for(const k of kits){
 assert.deepEqual(proof.stamps.find(v=>v.name===k.name).cost,k.cost);
 charge(k.cost);
 for(const {xyz:[x,y,z],kind} of k.roots){
  if(kind.includes('Foundation'))box('Deck','slab','#c9d3de',[8,8,1],[x,y,z]);
  if(kind.includes('PillarBase'))box('Bearing','column','#97a3ae',[4,4,2],[x,y,z+1]);
  if(kind.includes('PowerPole'))box('Circuit 3','tiein','#ffd54f',[.4,.4,7],[x,y,z+3.5]);
  if(kind.includes('Storage'))box('Nuclear Pasta dispatch','storage','#b48cff',[5,11,8],[x,y,z+4]);
 }
 for(const {p,q,role} of k.members){
  const [x,y,z]=q.map((n,i)=>n-p[i]),l=Math.hypot(x,y,z),v=[0,-z,y,l+x],d=Math.hypot(...v);
  box(role,'column','#647383',[l,.55,.55],p.map((n,i)=>(n+q[i])/2),d<1e-7?[0,0,1,0]:v.map(n=>n/d));
 }
}
charge(proof.machines[0].cost);
for(const v of proof.cables)charge(v.cost);
for(const key of ['power','branch']){
 const [a,b]=read(key).sockets.map(v=>[v.x/100,v.y/100,v.z/100]);
 links.push({pkg:0,mode:'power',a,b,fieldRoute:true});
}
for(const pts of Object.values(axis))for(let i=1;i<pts.length;i++){
 const a=pts[i-1],b=pts[i];
 if(Math.hypot(...a.map((x,k)=>x-b[k]))<2.45)belts.push(...a,...b);
}
const {min,max}=read('fit-pilot').frm.BoundingBox;
box('PA-101 · measured envelope','process','#f0a35e',['x','y','z'].map(k=>(max[k]-min[k])/100),['x','y','z'].map(k=>(max[k]+min[k])/200));
for(const [text,at] of [['C6 · Copper Powder',[1470.5,58.5,177]],['C7 · Cubes',[1431.5,96.5,177]]])markers.push({pkg:0,kind:'dock',at,text});
const test=read('match-duty');
assert(test.pass && test.minimumSpare >= 447*.25 && !test.trip && test.maximumDischarge===0);
const campaign=fs.existsSync(root+'commission/campaign-duty.json')?read('campaign-duty'):null;
const boosted=Math.abs(proof.machines[0].pending-.42)<.0001;
const supplied=Math.abs(proof.machines[0].pending-.50)<.0001;
assert(supplied||boosted||Math.abs(proof.machines[0].pending-.40)<.0001,'Check saved accelerator clock');
if(boosted){
 assert(campaign?.pass && campaign.clock===42 && campaign.minimumSpare>=120 && campaign.peak<=480);
 const study=read('campaign-decision').study;
 assert(study.resets>=2 && study.after>=400 && study.minimumProjected>=120);
}
if(supplied){
 const run=read('supplement-duty'),study=read('supplement-decision').study;
 assert(run.pass && run.clock===50 && run.minimumSpare>=150 && run.peak<=600);
 assert(study.resets>=2 && study.after>=400 && study.spare>=150 && study.arrivalRate>=47);
}
const rate=supplied ? .25 : boosted ? .21 : .2;
const duty=supplied?'50% with W1 copper via HM-1. 50 powder/min, 0.25 cubes/min, 600 MW peak. Return to 40% on local supply.':boosted?'G6 online. Finite 42% order at 42 powder/min. Return to 40% for steady operation.':'40% matches the copper line at 40 powder/min.';
const fieldNote='269 paid placements. The accelerator is shown at its measured outer bounds. The elevator accepted the 30% pilot. A full 40% cycle passed with 447 MW peak and 275 MW minimum grid spare. '+duty+' Clear the canopy and provide walking access.';
const files={drawings:['site-cad/C8-field.png','commission/C8-ring.png','commission/C8-curve.png'],dxf:['site-cad/C8-field.dxf']};
if(supplied)files.drawings.unshift('commission/C8-supplied.png');
const p={id:'F-C8',kind:'site',type:'production',title:'C8 · Particle Accelerator',what:'Nuclear Pasta',at:[1416,148,176],size:[72,40,32.27],footprint:{x0:1380,x1:1452,y0:128,y1:168,z:176},
 equipment:{process:1,storage:1},machines:2,powerMW:1500,drawMW:1500,stage:'S1',facts:{item:'Nuclear Pasta',rate},files,bom:total,fieldCost:counts,fieldNote,tasks:[],tiles:[],blueprints:[],docks:{
 input:[{tag:'C6',item:'Copper Powder',ratePerMin:rate*200},{tag:'C7',item:'Pressure Conversion Cube',ratePerMin:rate}],
 output:[{tag:'C8',item:'Nuclear Pasta',kind:'dispatch',ratePerMin:rate}]},
 bomSource:'Four paid stamps, one hand-placed accelerator and two external power cables.',
 installedNote:'Four structural and belt stamps are installed. See the field drawing for the accelerator and its service connections.',
 peakLoad:true,gates:{}};
if(supplied){
 p.powerMW=600;p.drawMW=600;
 p.facts.inputs={'Copper Powder':50,'Pressure Conversion Cube':.25};
 p.title='C8 · Particle Accelerator · 50% operating setting';
 p.what='Nuclear Pasta · 0.25/min';
}
const power={source:'grid',requiredMW:1875,spareMW:read('preflight').record.minimumSpare,totalDemandMW:1500,marginPct:25,
 tieIn:links[0].a,text:'Circuit 3 · 1,500 MW full speed. '+duty,note:fieldNote};
if(supplied){
 const study=read('supplement-decision').study;
 Object.assign(power,{requiredMW:750,spareMW:study.spare+600,totalDemandMW:600});
}
const plan={name,meta:{name:'C8 · Nuclear Pasta',tier:8,unlocks:'save',run:name,generated:proof.saved,fieldSave:{file:proof.source,session:'test',saved:proof.saved,tier:8},modes:['belt'],belt:'Mk1',designer:'Field'},
 summary:{sites:1,links:0,powerLines:2,machines:2,tiles:0,handPlaced:1,power,gatesPass:null,gates:{},targets:[],stages:1},
 packages:[p],fieldChecks:[fieldNote,proof.source+' · '+proof.hash.slice(0,12)+' · '+proof.connections.length+' field conveyor joints confirmed in this save.'],
 stages:[{id:'S1',packages:[p.id],sites:[p.id],title:'Nuclear Pasta',why:'Run 100 cycles for Phase 4.',delivers:['Nuclear Pasta · '+rate+'/min target'],bom:total,power:{...power,demandMW:power.totalDemandMW,supplyMW:power.spareMW,ok:supplied},tasks:[]}],
 bom:{items:Object.keys(total).length,total,note:'Measured inventory deductions for four structural and conveyor stamps, one accelerator and two power cables.'},
 checks:{tier:8,ok:true,basis:'the unlocked recipes and paid field kits',notMakeable:[]},siteDrawings:['site-cad/C8-field.png'],
 extent:[1380,54,1476,176],center:[1428,115,176],geometry:{groups,lines:{0:{belts,lifts:[],pipes:[],rails:[]}},markers,links,tiles:[],outlines:[],labels:[{pkg:0,text:'F-C8',at:[1416,148,211]}]}};
assert.equal(groups.reduce((a,g)=>a+g.n,0)+5+links.length,269);
console.log(publishPlan(root,process.argv[2]||'tools/viewer/runs/test',plan));
