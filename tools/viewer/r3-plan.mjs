// Apply survey additions to a fresh planner export. Leave the four hall
// placements in the core fabrication record unchanged.
import assert from 'node:assert/strict';
import path from 'node:path';
import fs from 'node:fs';

function plus(base,extra) {
  const result={...base};
  for(const [k,v] of Object.entries(extra)) result[k]=(result[k]||0)+v;
  return result;
}

export function rooftop(run,plan,put,tiles) {
  const f=JSON.parse(fs.readFileSync(path.join(run,'field.json'),'utf8'));
  const pi=plan.packages.findIndex(p=>p.id==='F-R3'), hall=plan.packages[pi];
  const line=plan.packages.find(p=>p.id==='PL-F-R3');
  const lib=plan.library, stage=plan.stages[0];
  if(hall.issuedWalls && lib.dir==='installed') {
    const issued=JSON.parse(fs.readFileSync(path.join(run,'commission/works.json'),'utf8'));
    assert.deepEqual(line.points,issued.route);
    assert.deepEqual(hall.bom,lib.bom);
    for(const {kind,xyz:[x,y,z]} of issued.roots) {
      const gate=kind==='Build_Wall_Concrete_Gate_8x4_C';
      const band=kind==='Build_SteelWall_8x1_C';
      if(!gate&&!band&&kind!=='Build_Wall_Concrete_8x4_C')continue;
      const h=band?1:4, side=x===712||x===792;
      put(pi,'wall-'+kind,gate?'East gate':'R3 wall',gate?'door':band?'band':'plinth',
        side?[.5,8,h]:[8,.5,h],[x,y,z+h/2],0,gate?'East stair entrance':'Installed R3 wall','wall');
    }
    for(const [x,y,z] of issued.route.slice(1,-1))
      put(pi,'r3-relay','West relay','tiein',[.38,.38,7],[x,y,z-3.5],0,'Circuit 3 · West relay');
    put(pi,'r3-shelf','Power shelf','concrete',[8,8,1],issued.shelf,0,'West electrical shelf','structure');
    plan.fieldChecks=[hall.fieldNote];
  } else {
  assert.equal(hall.tiles,4);
  assert.deepEqual(hall.at,[752,-688,176]);
  assert.deepEqual(line.ends[0],f.route[0]);
  assert.deepEqual(plus(plus(hall.bom,f.extra),f.powerBom),f.total);
  const note='R3 design only. Require 80 plastic and 40 copper sheets per minute. Verify circuit 3 under load. Hall checks exclude the field structures.';
  plan.fieldChecks.unshift(note,...f.manual);
  hall.fieldNote=note;
  hall.files.drawings.unshift('site-cad/R3.png');
  hall.files.dxf.unshift('site-cad/R3.dxf');
  plan.siteDrawings.unshift('site-cad/R3.png');
  hall.bom=plus(hall.bom,f.extra);
  hall.bomSource=f.note;
  lib.bom=plus(lib.bom,f.extra);
  lib.note='Design only. Field supports and access are separate from the hall manifest. Verify placement in game.';
  for(const [tag,id,kind,sizeM,names] of [
    ['Bearing','B04','Bearing frame',[40,32,4],['BR1','BR2']],
    ['Access','B05','East stair',[16,32,20],['ST1']]
  ]){
    const name='HUB-R3-'+tag;
    const stamps=f.stamps.filter(s=>s.name===name);
    const placements=stamps.length;
    assert.equal(placements,names.length);
    const file=path.basename(stamps[0].file);
    for(const ext of ['','cfg'])
      assert.equal(fs.realpathSync(path.join(run,lib.dir,file+ext)),fs.realpathSync(path.join(run,stamps[0].file+ext)));
    lib.list.push({id,name,file,kind,sizeM,placements,uses:[{site:hall.id,tiles:names,placements}],bom:stamps[0].cost});
    hall.blueprints.push({id,name,count:placements,tiles:names});
    hall.files.blueprints.push(stamps[0].file);
    stamps.forEach(({anchor:[x,y,z]},i)=>{
      const [w,d]=sizeM;
      const pts=[[-1,-1],[1,-1],[1,1],[-1,1],[-1,-1]].map(([u,v])=>[x+u*w/2,y+v*d/2,z+.25]);
      tiles.push({pkg:pi,bp:id,tile:names[i],pts});
    });
  }
  lib.blueprints=lib.list.length;
  hall.tiles=lib.placements=plan.summary.tiles=f.stamps.length;
  plan.bom={total:f.total,items:Object.keys(f.total).length,note:f.note};
  stage.bom=stage.cumulative=f.total;
  stage.stock.short=f.short;
  stage.stock.covered=!Object.keys(f.short).length;
  const points=f.route;
  const dist=points.slice(1).reduce((s,b,i)=>s+Math.hypot(...b.map((v,j)=>v-points[i][j])),0);
  Object.assign(line,{title:'Proposed west feeder from R2',points,ends:[points[0],points.at(-1)],
    deckCenters:[[684,-676,158]],lengthM:Math.round(dist*10)/10,fieldRoute:true,
    bom:f.powerBom,bomSource:'Estimate for the west shelf, two poles and three spans'});
  }
  for(const {a,b,role} of f.blocks) {
    const d=b.map((v,i)=>v-a[i]),len=Math.hypot(...d);
    const [x,y,z]=d.map(v=>v/len);
    const q=x<-.99999999?[0,0,1,0]:[0,-z,y,1+x];
    const panel=['landing','stair'].includes(role), w=role==='rack'?.13:.36;
    const size=panel?[len,4,.2]:[len,w,w];
    const c=a.map((v,i)=>v+d[i]/2);
    if(panel)c[2]-=.1;
    put(pi,'r3-'+role,'R3 '+role,role,size,c,0,(hall.issuedWalls?'Installed ':'Proposed ')+role+' / R3','structure',q.map(v=>v/Math.hypot(...q)));
  }
  put(pi,'r2-roof','Existing R2 roof','concrete',[104,40,1],[740,-684,170.5],0,'Existing R2 roof / context only','structure');
  put(pi,'east-terrace','E1 terrace','concrete',[16,40,1],[800,-684,157.5],0,'Existing terrace / context only','structure');
}
