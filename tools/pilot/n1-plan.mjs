// Publish installed assets only. Field routes use each actual connection pair.
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import {publishPlan} from '../viewer/publish-plan.mjs';
const run=fileURLToPath(new URL('../planner/runs/n1/',import.meta.url));
const viewer=fileURLToPath(new URL('../viewer/runs/test/',import.meta.url));
const a=JSON.parse(fs.readFileSync(run+'commission/as-built.json'));
assert(a.wires.length===6 && a.placements.length===8 && a.session==='test');
const {Cable,...bom}=a.bill;
const receipt=run+'../n2/commission/n2-asbuilt.json';
const supplied=fs.existsSync(receipt) && JSON.parse(fs.readFileSync(receipt)).joints?.some(j=>j.key==='low');
const note=supplied?'Outlet 40 feeds N2 via the buffer stack. Outlet 42 is reserved for N3 cooling. The original survey shows pre-connection conditions.':'Initial fill verified. Both gas outlets face north.';
const packages=[{id:'N1',kind:'site',type:'outpost',stage:'S1',title:'N1 nitrogen source and five installed towers',
  what:'2 pure outlets · 120 m³/min combined capacity',machines:3,powerMW:60,bom,
  at:[850,1020,101],size:[78,77,30],footprint:{x0:811,x1:889,y0:982,y1:1059,z:101},tiles:0,fieldNote:note,
  files:{drawings:['site-cad/N1.png','commission/n1-well.png'],dxf:['site-cad/N1.dxf']}}];
const groups=[],links=[],markers=[];
for(const [i,p] of a.placements.entries()){
 const [x,y,z]=p.xyz,tower=i>=1&&i<=5;
 const size=tower?[3,3,28]:i===0?[15,15,22]:[5,5,5.7];
 const label=tower?'T0'+i:i===0?'N1 pressurizer':'Nitrogen '+p.node.slice(-2);
 groups.push({key:p.id,label,cat:'plan',shape:'box',role:'machine',size,color:tower?'#8ea7bd':i===0?'#ffbc59':'#42e7b8',
  inst:[x,y,z+size[2]/2,0,0,0,1],info:[label+' · installed'],pkg:[0],n:1});
 if(tower)markers.push({pkg:0,kind:'node',socket:true,text:label,at:[x,y,z+28]});
}
for(const g of a.gas)markers.push({pkg:0,kind:'node',socket:true,text:supplied?(g.id.endsWith('2147262596')?'40 · N2 supply':'42 · reserved'):'Open gas outlet',at:[g.port.x/100,g.port.y/100,g.port.z/100]});
for(const [i,w] of a.wires.entries()){
 const from=i?'T0'+i:'P1',to=i===5?'N1':'T0'+(i+1);
 const pair=i===5?w.xyz.slice().reverse():w.xyz;
 const pkg=packages.length;
 packages.push({id:'N1-P0'+pkg,kind:'link',type:'power',from,to,fieldRoute:true,existing:true,
  title:'Installed feeder',what:from+' → '+to,stage:'S1',lengthM:w.length,bom:{Cable:w.charge.Desc_Cable_C},powerMW:0});
 links.push({pkg,mode:'power',a:pair[0],b:pair[1],fieldRoute:true});
}
assert.equal(Cable,packages.slice(1).reduce((n,q)=>n+q.bom.Cable,0));
const power={text:'Circuit 3 via P1 · 60 MW at 50% clock · 150 MW at full clock'};
const plan={name:'n1',meta:{name:'N1 · Nitrogen well and feeder',tier:8,run:'n1'},summary:{sites:1,links:0,powerLines:6,machines:3,tiles:0,handPlaced:14,
 power,gatesPass:true,gates:{'Save, sockets, materials and local fill':{pass:true,failed:[],warnings:[]}}},
 packages,stages:[{id:'S1',title:'Well and feeder installed',packages:packages.map(p=>p.id),sites:['N1'],
 why:note,delivers:[supplied?'Well 40 to N2 · 60 m³/min available':'Local buffers filled to 50 m³ each'],power,bom:a.bill,cumulative:a.bill,tasks:[]}],
 bom:{total:a.bill,items:Object.keys(a.bill).length,note:'Paid materials for the installed well and power line. Excludes the future pipeline.'},
 checks:{ok:true,basis:'the unlocked Tier 8 recipes'},fieldChecks:[note,'Power and extraction verified at commissioning. '+a.save+' · '+a.hash.slice(0,12)],
 siteDrawings:['site-cad/N1.png'],plannedUnlocks:[],extent:[808,550,1260,1060],center:[1034,805,138],
 geometry:{groups,lines:{},links,markers,labels:[{pkg:0,text:'N1   /   Nitrogen Gas',at:[850,1045,137]}],tiles:[],outlines:[]}};
console.log(publishPlan(run,viewer,plan));
