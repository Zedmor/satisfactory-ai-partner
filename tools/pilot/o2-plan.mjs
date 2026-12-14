// Publish the installed plant and its commissioned oil pipeline. Keep drafts out of the viewer.
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
import {publishPlan} from '../viewer/publish-plan.mjs';
import * as K from '../planner/bp-kit.mjs';
const run=fileURLToPath(new URL('../planner/runs/o2/',import.meta.url));
const viewer=fileURLToPath(new URL('../viewer/runs/test/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(run+k+'.json'));
const design='commission/plan-before-plant';
if(!fs.existsSync(run+design+'.json'))fs.copyFileSync(run+'viewer/o2/plan.json',run+design+'.json');
const p=read(design),a=read('commission/verified-plant'),f=read('commission/frame'),m=read('commission/process');
assert.equal(a.checks.reduce((n,b)=>n+b.count,0),266);
const keys={HighSpeedWire:'Quickwire',Rubber:'Rubber',Cement:'Concrete',SteelPlate:'Steel Beam',Wire:'Wire',IronPlate:'Iron Plate',CopperSheet:'Copper Sheet',Cable:'Cable',Motor:'Motor',ModularFrame:'Modular Frame',SteelPipe:'Steel Pipe',IronRod:'Iron Rod',SteelPlateReinforced:'Encased Industrial Beam',IronPlateReinforced:'Reinforced Iron Plate'};
function labels(items){return Object.fromEntries(Object.entries(items).map(([k,n])=>{
 const label=keys[k.slice(5,-2)];assert(label);return [label,n];
}));}
const line=p.packages[0],g=p.geometry;
p.meta.name='O2 · North polymer works A · Installed';
const main=read('commission/main'),receipt=read('commission/verified-main');
const kits=receipt.kits.map(k=>({...read('commission/'+k.id),...k}));
const as=read('commission/design/as-built'),unit=read('commission/design/layout');
for(const [id,key] of [['G4','layout']]){
 const kit=read('commission/design/'+key);
 kits.push({...kit,id,path:'design/placed-'+kit.name,bp:'commission/design/'+kit.name,pose:[...kit.origin,0]});
}
const {results:r,deliveries,duty}=read('commission/design/production');
const proven=duty?.secondsAtTarget>=60 && duty.batteryGain>0 && duty.plasticSent>0 && duty.computersDispatched>0 && r.peakMW===250;
const shipped=deliveries.totals.Desc_Computer_C||0;
assert(as.switched && r.sent>0 && r.peakMW>=125);
const startup=r.asOf.slice(0,16).replace('T',' ')+' PST · '+r.plastic+' plastic/min · '+r.fuel+' m³/min fuel · '+r.sent+' plastic sent to R2 · '+shipped+' computers dispatched.';
assert.deepEqual(as.ramp.shards,[0,1]);
const trial=read('commission/design/duty-20261212-203806');
assert(trial.results.secondsAtTarget>=90 && trial.samples.every(v=>v.full&&v.mw>333&&v.plastic>=79.9&&v.fuel>26.6&&v.energy===100));
const live='Line A · 120 m³/min crude · 80 plastic/min · 26.67 m³/min fuel design · 333.3 MW G4 with one Power Shard.';
const note='Deck, five refineries, '+receipt.length.toFixed(1)+' m crude line, 100 MWh storage installed. '+live;
p.fieldChecks=[note,"Original B1 test · "+startup,a.save+' / '+a.hash.slice(0,16)+' / 266 placements and three separate fluid networks.'];
p.fieldChecks.push(receipt.save+' / '+receipt.hash.slice(0,16)+' / 49 pipeline parts and nine reciprocal joints.');
const total={...a.total};
for(const [k,v] of Object.entries(as.total))total[k]=(total[k]||0)+v;
for(const [k,v] of Object.entries(receipt.total))total[k]=(total[k]||0)+v;
const bom=labels(total);
p.bom={total:bom,items:Object.keys(bom).length,note:'Net charges through the G4 installation including field cables and the fuel joint. Excludes pre-existing extractor.'};
const power={text:'333.3 MW with one shard. 177.6 MW process and extraction ceiling. 100 MWh storage. B1 held 100% throughout the full-load test.'};
p.summary={sites:1,links:0,powerLines:7,machines:13,tiles:2,handPlaced:11,power,gatesPass:true,
 gates:{'Installed parts and receipts':{pass:true,failed:[],warnings:proven?[]:['Check sustained 60 plastic and 20 m³ fuel per minute']}}};
p.fieldChecks.unshift(trial.results.secondsAtTarget+' s at 80 plastic/min, 26.67 m³ fuel/min and 333.3 MW. B1 held full charge. Minimum observed G4 fuel inlet '+Math.min(...trial.samples.map(v=>v.fuelInlet)).toFixed(1)+' m³. Allow more plastic production for R2 and R3.');
if(proven)p.fieldChecks.push(duty.secondsAtTarget+' s at startup rates in the field test. B1 gained '+duty.batteryGain+' MWh across the trial. '+duty.plasticSent+' plastic and '+duty.computersDispatched+' computers transferred during the trial.');
p.packages=[line];
line.what='Installed · 80 plastic/min · R2 + R3 require 136/min';
line.asBuilt={note:'Frame at 524, −228, 124 yaw 0°. Process anchor 524, −232, 136 yaw 90°. Measured inlet 538, −212, 137.75. Do not restamp this site.'};
line.bom=bom;line.bomSource='Native receipts';line.tasks=[];line.tiles=p.summary.tiles=2+kits.length;delete line.fill;
line.asBuilt.note+=' Pipeline and G4 anchors (X, Y, Z, yaw) '+kits.map(t=>t.id+' '+t.pose.join(', ')).join(' / ')+'.';
line.title='O2-A · North polymer works';
line.powerMW=0;
line.fieldNote='27 piers and 61 steel members support 85 floor slabs. Allow 137.6 MW for processing plus power for extraction. G4 uses 26.67 m³/min fuel at 133.33%. One Power Shard moved from the limestone miner. ST-102 supplies R2, R3 and the second legacy board assembler via inventory transfers.';
line.facts.inputs={'Crude Oil':120};
delete line.facts.external['Crude Oil'].stock;
delete line.facts.external['Crude Oil'].stockHours;
line.files={drawings:['site-cad/O2-plant.png','commission/o2-process.png','commission/o2-frame.png','commission/o2-source.png'],
 dxf:['site-cad/O2-plant.dxf'],blueprints:[f,m].map(u=>u.bp+'.sbp')};
fs.mkdirSync(run+'installed',{recursive:true});
line.files.drawings.unshift('site-cad/O2-main.png','commission/o2-main.png');
line.files.dxf.unshift('site-cad/O2-main.dxf','site-cad/O2.dxf');
line.files.drawings.push('site-cad/O2.png');
line.files.blueprints.push(...kits.map(t=>t.bp+'.sbp'));
const list=[f,m,...kits].map((u,i)=>{
 const id=u.id||(i?'Process':'Frame'),name=u.name;
 const r=read('commission/'+(u.path||'placed-'+id));
 assert.deepEqual(u.cost,r.charged);
 assert.deepEqual(r.pose,u.pose||[...(u.anchor||u.origin),u.yaw]);
 for(const e of ['.sbp','.sbpcfg']){
  const t=run+'installed/'+name+e;
  if(!fs.existsSync(t))fs.symlinkSync('../'+u.bp+e,t);
  assert.equal(fs.realpathSync(t),fs.realpathSync(run+u.bp+e));
 }
 const h=Object.values(r.bounds);
 const sizeM=id==='G4'?[24,24,32]:i<2?[40,136,i?32:12]:['x','y','z'].map(c=>Math.ceil((Math.max(...h.map(b=>b[c+'2']))-Math.min(...h.map(b=>b[c+'1'])))/100)+1);
 return {id,name,file:name+'.sbp',kind:id,sizeM,placements:1,
 uses:[{site:line.id,tiles:[id],placements:1}],bom:labels(u.cost)};
});
p.library={dir:'installed',list,note:'Historical paid stamps. Original crude joints retained. Do not restamp installed equipment.'};
line.blueprints=list.map(({id,name})=>({id,name,count:1,tiles:[id]}));
p.stages=[{id:'S1',title:'Line A · Full clocks installed',packages:[line.id],sites:[line.id],
 why:note,delivers:[live],power,bom,cumulative:bom,tasks:[]}];
p.siteDrawings=['site-cad/O2.png','site-cad/O2-main.png','site-cad/O2-plant.png'];
// Only surveyed equipment enters the paid totals.
if (['png','dxf'].every(ext=>fs.existsSync(run+'site-cad/O2-G4.'+ext))) {
 const sheet='site-cad/O2-G4.png',trend='site-cad/O2-startup.png';
 const ramp='site-cad/O2-ramp.png';
 p.siteDrawings.unshift(ramp,sheet,trend);
 line.files.drawings.unshift(ramp,sheet,trend);
 line.files.dxf.unshift('site-cad/O2-G4.dxf');
 p.fieldChecks.push(as.save+' / '+as.hash.slice(0,16)+' / nine crude and two fuel joints verified in save. Oil through the original joint verified.');
 for(const d of as.discrepancies)p.fieldChecks.push(d.name+' listed on network '+d.network+', socket IDs '+d.ports.join('/')+'. Flow verified. Leave in place.');
 p.fieldChecks.push(as.switched?'B1 connected to the G4 circuit.':'B1 charging from C1. Disconnect the temporary lead before joining B1 to G4.');
}
g.groups=g.groups.filter(t=>/^(Build_|fluid-|F-O2-slab|beam-rack)/.test(t.key));
for(const t of g.groups)t.info=t.info.map(s=>s.split(' · tile')[0]);
const refinery=g.groups.find(t=>t.key.startsWith('Build_OilRefinery'));
m.machines.forEach(({at:[x,y]},i)=>assert.deepEqual(refinery.inst.slice(i*7,i*7+2),[x,y]));
function add(label,center,size,rot,color='#7a92ac'){
 const key=label+'|'+size.join('x');
 let t=g.groups.find(q=>q.key===key);
 if(!t){t={key,label,cat:'plan',role:'structure',color,shape:'box',size,inst:[],info:[],pkg:[],n:0};g.groups.push(t);}
 t.inst.push(...center,...Object.values(rot));t.info.push(label);t.pkg.push(0);t.n++;
}
for(const {center} of f.pads)add('Footing',center,[8,8,4],K.quatYaw(0));
for(const {center,depth} of main.pads)add('Crude support',center,[8,8,depth],K.quatYaw(0));
for(const {p:a,q:b,role} of [...f.members,...main.members]){
 const d=K.sub(b,a),u=K.unit(d),v=K.unit(K.cross(Math.abs(u[2])>.99?[0,1,0]:[0,0,1],u));
 add(role,K.mul(K.add(a,b),.5),[K.len(d),1,1],K.quatFromAxes(u,v));
}
const mid=(a,b)=>K.mul(K.add(a,b),.5);
function span(label,[a,b],width){
 const d=K.sub(b,a),u=K.unit(d),v=K.unit(K.cross(Math.abs(u[2])>.99?[0,1,0]:[0,0,1],u));
 add(label,mid(a,b),[K.len(d),width,width],K.quatFromAxes(u,v),'#feb64b');
}
for(const row of as.links)span(row.key,row.points,.18);
span('Generator wire',unit.power,.18);
for(const at of [as.installed['pump-mast'],unit.pole,as.installed['b1-west'],as.installed['b1-east']])add('O2 pole',K.add(at,[0,0,3.5]),[.45,.45,7],K.quatYaw(0),'#feb64b');
add('G4 · 333.3 MW envelope',K.add(unit.gen,[0,0,13.3]),[20,20,26.6],K.quatYaw(0),'#36b8a7');
add('B1 · 100 MWh envelope',K.add(as.installed.starter,[0,0,6]),[8,8,12],K.quatYaw(0),'#e5a449');
g.lines[0].pipes.push(...unit.inlet,...unit.tie);
g.tiles=[];g.links=[];g.outlines=[];
g.labels=[{pkg:0,text:'O2-A   /   Installed',at:[524,-228,172]}];
const pts=[main.start,...read('commission/main-trace'),main.end];
for(let i=1;i<pts.length;i++)g.lines[0].pipes.push(...pts[i-1],...pts[i]);
g.markers=[{pkg:0,kind:'tiein',at:main.end,text:'Crude inlet · flow verified'},
 {pkg:0,kind:'tiein',at:main.start,text:'Node 458 · Extractor outlet'}];
g.markers.push({pkg:0,kind:'tiein',socket:true,at:K.add(unit.gen,[0,0,26.6]),text:'G4 · 333.3 MW · 1 shard'});
g.labels.push({pkg:0,text:'Oil main   /   In service',at:[514,-141,148]});
p.extent=[474,-302,562,-24];p.center=[518,-163,142];
console.log(publishPlan(run,viewer,p));
