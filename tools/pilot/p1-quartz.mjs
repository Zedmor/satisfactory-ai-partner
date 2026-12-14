// L-02. Each stake has a positive ground trace in the running world.
// Survey metres, east +X, south +Y. Keep both equipment sockets level.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
const folder=fileURLToPath(new URL('../planner/runs/l2-live/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(folder+k+'.json'));
const xyz=o=>[o.x,o.y,o.z].map(n=>n/100);
const survey=read('quartz-ports'),mine=read('quartz-miner');
const start=xyz(mine.belt.Output0),end=xyz(survey.hall.ConveyorAny0);
const [X,Y,Z]=start,H=150,H2=140;
const name='HUB-P1-Quartz',origin=[1592,236,80];
const {base,lib,objects,pads,members,runs,foot,small,merge,add,steel,poly,gradeY,line,checked,finish}=
 conveyorKit(folder,origin,start,90,1972900000);
const slope=(H-Z)/(61-Y-4);
const level=y=>Z+(y-Y-2)*slope,node=y=>[y,level(y),slope];
gradeY([[Y,Z,0],node(Y+4),node(-12)]);
gradeY([node(-12),node(26)]);
gradeY([node(26),node(57),[61,H,0]]);
const diag=i=>[X-i,77+i,H];
poly([[X,77,H],diag(18)]);
for(let i=51;i<=216;i+=33)poly([diag(i)]);
poly([diag(219),[1696,296,H]]);
for(let x=1644;x>=1332;x-=52)poly([[x,296,H]]);
poly([[1290,296,H]]);poly([[1278,296,H],[1278,302,H]]);
gradeY([[302,H,0],[306,149.5,-.25],[342,140.5,-.25],[346,H2,0]]);
poly([[1278,384,H2],[1268,394,H2]]);
poly([[1239,423,H2],[1239,432,H2]]);
poly([[1239,476,H2]]);
poly([[1239,518,H2],[1246.5,518,H2]]);
const {maxGrade,tip,last,length}=finish();
assert(maxGrade<.45&&K.len(K.sub(tip,K.sub(end,[2,0,0])))<1e-5);
const merger=K.sub(end,[1,0,0]);
const receiver=add(merge,merger);
K.connect(last,'ConveyorAny1',receiver,'Input1');
const [ra,rb,rc]=['a','b','c'].map(t=>read('quartz-pier-'+t));
const bearings=[...ra.filter(p=>![-39,292,326,402,426,503,515].includes(p.y)&&p.x!==1280),
 ...rb.filter(p=>[-35,330,400,500,516].includes(p.y)),
 ...rc.filter(p=>[356,410,419].includes(p.y))];
const postsAt=[];
for(const {x,y,z:g,resolved} of bearings){
 assert(resolved,[x,y].join(','));
 const pickup=x===1338,diagonal=y>77&&y<296,down=x===1278,approach=x===1239||y>=400;
 const h=pickup?(y===410?123:152):x>1939&&y<61?level(y):down?Math.max(140,Math.min(150,150-(y-304)*.25)):approach?140:150;
 const pole=pickup||[1332,1410,1488,1566,1644].includes(x)||[295,238,184,130,75,9,-15].includes(y);
 const ground=g/100,compact=y===-35||x===1239||y===419||y===356||y===300;
 const center=[x,y,compact?Math.floor(ground)-1:Math.floor(ground)];
 add(compact?small:foot,center);
 pads.push({center,small:compact,ground});
 const top=h-.78,high=[x,y,top],low=[x,y,center[2]+2];
 assert(top>low[2],x+','+y);
 steel(low,high,'column');
 const axis=diagonal?[Math.SQRT1_2,Math.SQRT1_2,0]:y===296?[0,1,0]:[1,0,0];
 const cap=s=>K.add(high,K.mul(axis,s));
 if(pickup){postsAt.push([x,y,h+6]);steel(cap(-.8),cap(.8),'cap');continue}
 const far=pole?3.6:1.85;
 steel(cap(-1.85),cap(far),'cap');
 if(top-low[2]>4)for(const t of [-1.65,far-.2])steel([x,y,top-2.5],cap(t),'knee');
 if(pole)postsAt.push(K.add(cap(3),[0,0,6.78]));
}
const poles=[xyz(survey.station.PowerConnection),...postsAt.sort((a,b)=>a[0]===1338&&b[0]===1338?b[1]-a[1]:a[0]===1338?-1:b[0]===1338?1:a[0]-b[0]||b[1]-a[1]),xyz(mine.electric.PowerInput)];
for(const [a,b,c] of [
 [[1278,380,139],[1278,384,139],[1262,400,139]],
 [[1243,419,139],[1239,423,139],[1239,451,139]],
 [[1239,516,139],[1239,518,139],[1247.45,518,139]]]){
 steel(a,b,'turn');steel(b,c,'turn');
 steel(K.sub(a,[0,0,4]),K.add(b,K.mul(K.sub(c,b),.55)),'brace');
}
const local=p=>K.mul(K.sub(p,origin),100);
const V=([x,y,z])=>({x,y,z});
const posts=poles.slice(1,-1).map(([x,y,z])=>add(lib.get('Build_PowerPoleMk1_C',['10013']),[x,y,z-7]));
for(let i=1;i<posts.length;i++){
 const a=posts[i-1],b=posts[i],A=a.c[K.powerComp(a)],B=b.c[K.powerComp(b)];
 const from=local(poles[i]),to=local(poles[i+1]);
 assert(K.len(K.sub(from,to))<9000);
 const {e}=add(lib.get('Build_PowerLine_C',['10013']),poles[i+1]);
 e.specialProperties.source=K.objRef(A.instanceName);e.specialProperties.target=K.objRef(B.instanceName);
 const w=e.properties.mWireInstances.values[0].properties;
 w.Locations[0].value=V(from);w.Locations[1].value=V(to);
 w.CachedRelativeLocations[0].value=V(K.sub(from,to));w.CachedRelativeLocations[1].value=V([0,0,0]);
 e.properties.mCachedLength.value=K.len(K.sub(to,from));
 K.addWire(A,e.instanceName);K.addWire(B,e.instanceName);
}
const bp=K.makeBlueprint(base,name,objects,[90,74,10],'L-02   /   Quartz across Titan Forest. Connect receiver before mine and field power.');
bp.header.itemCosts=stampCost(objects,loadGameData().gameData.buildings,lib);
K.fixStructSizes(objects,bp.header.saveVersion);
const w=K.writeBlueprint(bp,folder,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
const check=K.checkReferences(copy.objects);
assert.deepEqual(check.errors,[]);
assert.equal(check.stats.conveyorLinks,2*runs.length);
assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
assert.equal(copy.objects.length,objects.length);
const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
const entities=copy.objects.filter(o=>o.transform).length;
console.log(name,entities,runs.length,length,maxGrade,pads.length,checked.length,cost);
const bounds={};
for(const o of copy.objects.filter(o=>o.transform)){
 const part=bounds[K.short(o.typePath)]??={n:0,v:[]};
 part.n++;
 K.tr(o).forEach((v,i)=>{
   const m=v/100+origin[i];
   part.v[i*2]=Math.min(m,part.v[i*2]??m);
   part.v[i*2+1]=Math.max(m,part.v[i*2+1]??m);
 });
}
fs.writeFileSync(folder+'quartz.json',JSON.stringify({name,origin,anchor:[1589,237,80],entities,start,merger,tip,end,poles,pads,members,line,runs,checked,length,maxGrade,cost,bounds},null,1)+'\n');
