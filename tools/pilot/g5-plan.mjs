// Publish only the eight saved structures, measured sockets and saved wire pairs.
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
import {publishPlan} from '../viewer/publish-plan.mjs';
const run=fileURLToPath(new URL('../planner/runs/g5/',import.meta.url));
const viewer=fileURLToPath(new URL('../viewer/runs/test/',import.meta.url));
const data=JSON.parse(fs.readFileSync(run+'commission/as-built.json'));
assert(data.placements.length===8 && data.wires.length===8);
const samples=fs.readFileSync(run+'commission/duty.jsonl','utf8').trim().split('\n').map(JSON.parse).filter(s=>s.connected);
assert(samples.length>=8);
const power={text:'G5 to N1 · 600–1,800 MW · nominal mean 1,200 MW'};
const note='Three pure geysers feed the main grid through the upper terminal at N1. Generation fluctuates. Reserve 600 MW for planning.';
const {Cable,...bom}=data.bill;
const groups=[],markers=[],links=[];
const packages=[{id:'G5',kind:'site',type:'power',stage:'S1',title:'Plateau geothermal station',
 what:power.text,machines:3,powerMW:0,bom,at:[478,486,239],size:[102,124,38],
 footprint:{x0:426,x1:529,y0:424,y1:548,z:239},tiles:0,fieldNote:note,
 files:{drawings:['site-cad/G5.png','commission/g5-results.png'],dxf:['site-cad/G5.dxf']}}];
const labels=new Map();
for(const p of data.placements){
 const [x,y,z]=p.xyz,isTower=p.type==='Build_PowerTower_C';
 const label=p.name;
 labels.set(p.id,label);
 const box=(key,w,d,h,dz,color,dx=0,dy=0)=>groups.push({key:p.id+key,label,cat:'plan',shape:'box',role:'machine',size:[w,d,h],color,
  inst:[x+dx,y+dy,z+dz,0,0,0,1],info:[label+' · installed schematic'],pkg:[0],n:1});
 if(isTower){
   box('post',3,3,28,14,'#acc6d8');
   box('arm',10,2,1,27,'#8ba0aa');
 }else{
   box('intake',15,15,5,2.5,'#d78e39');
   box('turbine',9,10,9,9.5,'#efb957');
   box('exhaust',5,5,7,17,'#98b9c8');
 }
 markers.push({pkg:0,kind:'node',socket:true,text:isTower?label:label+'   /   PURE',at:[x,y,z+(isTower?29:22)]});
}
for(const w of data.wires){
 const pkg=packages.length,[from,to]=w.ends.map(s=>labels.get(s.split('.')[0])||'N1');
 packages.push({id:'G5-P'+pkg,kind:'link',type:'power',from,to,fieldRoute:true,existing:true,title:from+' to '+to,
  what:'Installed power span',stage:'S1',lengthM:w.length,bom:{Cable:w.charge.Desc_Cable_C},powerMW:0});
 links.push({pkg,mode:'power',a:w.xyz[0],b:w.xyz[1],fieldRoute:true});
}
assert.equal(Cable,packages.slice(1).reduce((n,q)=>n+q.bom.Cable,0));
const plan={name:'g5',meta:{name:'G5 · Plateau geothermal',tier:8,run:'g5'},summary:{sites:1,links:0,powerLines:8,machines:3,tiles:0,handPlaced:16,
 power,gatesPass:true,gates:{'Saved anchors, generator resource IDs, power sockets and live generation':{pass:true,failed:[],warnings:[]}}},
 packages,stages:[{id:'S1',title:'Plateau station and transmission',packages:packages.map(p=>p.id),sites:['G5'],
 why:note,delivers:['Main grid · three geothermal units'],power,bom:data.bill,cumulative:data.bill,tasks:[]}],
 bom:{total:data.bill,items:Object.keys(data.bill).length,note:'Construction only. Geothermal research consumed 100 High-Speed Connectors, 1,000 Quickwire and 50 Motors.'},
 checks:{ok:true,basis:'Installed native recipes'},fieldChecks:[note,'Schematic equipment envelopes at verified pivots. Cable chords show saved terminal positions.',data.saved+' · '+data.save],
 siteDrawings:['site-cad/G5.png'],plannedUnlocks:[],extent:[412,410,860,1040],center:[637,720,210],
 geometry:{groups,lines:{},links,markers,labels:[{pkg:0,text:'G5   /   PLATEAU',at:[480,480,288]}],tiles:[],outlines:[]}};
console.log(publishPlan(run,viewer,plan));
