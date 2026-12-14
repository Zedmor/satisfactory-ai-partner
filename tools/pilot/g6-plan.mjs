// Render measured terminals and machine pivots from g5-verify --east.
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
import {publishPlan} from '../viewer/publish-plan.mjs';

const root=fileURLToPath(new URL('../planner/runs/g6/',import.meta.url));
const viewer=fileURLToPath(new URL('../viewer/runs/test/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(root+'commission/'+k+'.json'));
const data=read('as-built'),trial=read('result');
assert(data.placements.length===6 && data.wires.length===6);
assert(trial.seconds>=65 && trial.battery>=99.9 && trial.discharge===0);
const power={text:'Circuit 3 · 300 to 900 MW · nominal mean 600 MW'};
const note='The upper span crosses the cliff. The second pole serves both south-facing sockets. Count only 300 MW as dependable capacity.';
const {Cable,...bom}=data.bill;
const groups=[],markers=[],links=[];
const packages=[{id:'G6',kind:'site',type:'power',stage:'S1',title:'East basin geothermal station',
 what:power.text,machines:2,powerMW:0,bom,at:[2045,450,-13],size:[82,74,34],
 footprint:{x0:2004,x1:2086,y0:413,y1:487,z:-13},tiles:0,fieldNote:note,
 files:{drawings:['site-cad/G6.png','commission/G6-station.png'],dxf:['site-cad/G6.dxf']}}];
const labels=new Map();
for(const p of data.placements){
 const [x,y,z]=p.xyz, label=p.name;
 labels.set(p.id,label);
 const box=(key,w,d,h,dz,color,dx=0,dy=0)=>groups.push({key:p.id+key,label,cat:'plan',shape:'box',role:'machine',size:[w,d,h],color,
  inst:[x+dx,y+dy,z+dz,0,0,0,1],info:[label+' · installed schematic'],pkg:[0],n:1});
 let top;
 if(p.type==='Build_PowerTower_C'){
   top=28;
   box('post',3,3,28,14,'#acc6d8');
   box('arm',10,2,1,27,'#8ba0aa');
 }else if(p.type==='Build_PowerPoleMk1_C'){
   top=7;
   box('pole',.6,.6,7,3.5,'#acc6d8');
 }else{
   top=23;
   box('intake',15,15,5,2.5,'#d78e39');
   box('turbine',9,10,9,9.5,'#efb957');
   for(const dx of [-4,4])for(const dy of [-4,4]){
     box('pipe'+dx+','+dy,2,2,16,13,'#98b9c8',dx,dy);
     box('cap'+dx+','+dy,3,3,2,22,'#d78e39',dx,dy);
   }
 }
 const text=label+(label==='G61'?' · PURE':label==='G62'?' · NORMAL':'');
 markers.push({pkg:0,kind:'node',socket:true,text,at:[x,y,z+top+2]});
}
for(const w of data.wires){
 const pkg=packages.length,[from,to]=w.ends.map(s=>labels.get(s.split('.')[0])||'Circuit 3');
 packages.push({id:'G6-L'+pkg,kind:'link',type:'power',from,to,fieldRoute:true,existing:true,title:from+' to '+to,
  what:'Installed power span',stage:'S1',lengthM:w.length,bom:{Cable:w.charge.Desc_Cable_C},powerMW:0});
 links.push({pkg,mode:'power',a:w.xyz[0],b:w.xyz[1],fieldRoute:true});
}
assert.equal(Cable,packages.slice(1).reduce((n,q)=>n+q.bom.Cable,0));
const plan={name:'g6',meta:{name:'G6 · East basin geothermal',tier:8,run:'g6'},
 summary:{sites:1,links:0,powerLines:6,machines:2,tiles:0,handPlaced:12,power,gatesPass:true,
 gates:{'Saved placements, geysers, cable terminals, material balance and live generation':{pass:true,failed:[],warnings:[]}}},
 packages,stages:[{id:'S1',title:'East basin and cliff crossing',packages:packages.map(p=>p.id),sites:['G6'],
 why:note,delivers:['Circuit 3 · 2 geothermal units'],power,bom:data.bill,cumulative:data.bill,tasks:[]}],
 bom:{total:data.bill,items:Object.keys(data.bill).length,note:'Materials charged by the game.'},
 checks:{ok:true,basis:'Installed native recipes'},fieldChecks:[note,'Schematic envelopes at saved pivots. Cables show socket chords.',data.saved+' · '+data.save],
 siteDrawings:['site-cad/G6.png'],plannedUnlocks:[],extent:[1764,228,2092,494],center:[1928,361,69],
 geometry:{groups,lines:{},links,markers,labels:[{pkg:0,text:'G6   /   EAST BASIN',at:[2040,450,32]}],tiles:[],outlines:[]}};
console.log(publishPlan(root,viewer,plan));
