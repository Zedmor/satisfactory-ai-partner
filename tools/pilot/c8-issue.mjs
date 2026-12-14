// C8 accelerator. All dimensions are in world metres. Purchase the accelerator in game.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {conveyorKit} from './conveyor-kit.mjs';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';
import assert from 'node:assert/strict';
export const root=fileURLToPath(new URL('../planner/runs/c8-accelerator/',import.meta.url));
const read=k=>JSON.parse(fs.readFileSync(root+'commission/'+k+'.json'));
const gd=loadGameData().gameData;
export const kitAt=(origin,idx)=>conveyorKit(root,origin,[0,0,0],0,1985000000+idx*10000,1);
export function issue(kit,key,origin,dims,rev=1){
 const {lib,objects,members,base,pads}=kit,name='HUB-P1-C8-'+key+'-R'+rev;
 const bp=K.makeBlueprint(base,name,objects,dims,'C8 · Nuclear Pasta · '+key+' · install bearings then deck. Field fit the accelerator on deck.');
 bp.header.itemCosts=stampCost(bp.objects,gd.buildings,{loaded:[...lib.loaded],bps:lib.bps});
 K.fixStructSizes(bp.objects,bp.header.saveVersion);
 const path='production/F-C8/issue/';
 const w=K.writeBlueprint(bp,root+path,name),copy=K.loadBlueprint(w.sbp,w.cfg,name);
 assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
 const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
 const roots=copy.objects.filter(o=>o.transform).map(o=>({kind:K.short(o.typePath),xyz:K.add(origin,K.mul(K.tr(o),.01))}));
 const data={name,origin:key==='Bents'?K.add(origin,[0,-1,0]):key==='Feed'?K.add(origin,[-1,0,0]):origin,modelOrigin:origin,yaw:0,roots,bp:path+name,entities:roots.length,cost,pads,members,runs:kit.runs};
 console.log(key,roots.length,cost);
 fs.writeFileSync(root+'commission/'+key+'.json',JSON.stringify(data,null,1)+'\n');
}
function build(){
 const {ground,pads,scan}=read('bearing'),volume=read('volume');
 assert(ground.length===8&&pads.length===32&&[...ground,...pads].every(r=>r[4]&&r[3]==='LandscapeStreamingProxy'));
 assert(scan.length>=200&&volume.length===1045&&[...scan,...volume].every(p=>!p.hit));
 const a=[1416,148,112],b=[1416,148,168],base=kitAt(a,0),deck=kitAt(b,1);
 const {steel}=base;
 const piers=ground.map(([x,y,z],i)=>{
  const h=[z,...pads.slice(i*4,i*4+4).map(p=>p[2])];
  const top=Math.ceil((Math.max(...h)+.08)*20)/20,center=[x,y,top-2];
  assert(Math.min(...h)>top-2&&Math.max(...h)<top);
  base.add(base.small,center);
  base.pads.push({center,ground:z});
  steel([x,y,top],[x,y,174.65],'column');
  return [x,y,top];
 });
 for(const [i,[x,y,z]]of piers.entries()){
  const dy=i<4?1:-1;
  steel([x,y,162],[x,y+dy*6,169],'knee');
  if(i%4!==0)steel([x,y,167],[x-5,y,174.65],'knee');
  if(i%4!==3)steel([x,y,167],[x+5,y,174.65],'knee');
  for(const j of [i<4?i+4:-1,i%4===0||i%4===2?i+1:-1]){
   if(j<0)continue;
   const [u,v,w]=piers[j];
   steel([x,y,z],[u,v,165],'brace');
   steel([u,v,w],[x,y,165],'brace');
  }
  if(i>=4)continue;
  steel([x,128,174.65],[x,168,174.65],'head');
  steel([x,y,169],[x,164,169],'chord');
  for(let n=0;n<6;n++){
   const t=(164-y)/6;
   steel([x,y+t*n,n%2?174.65:169],[x,y+t*(n+1),n%2?169:174.65],'web');
  }
 }
 for(const y of [130,140,148,156,166]){
  deck.steel([1380,y,174.7],[1452,y,174.7],'girder');
  deck.steel([1400,y,170],[1426,y,170],'chord');
  for(let n=0;n<6;n++){
   const x=1400+26*n/6;
   deck.steel([x,y,n%2?174.7:170],[x+26/6,y,n%2?170:174.7],'web');
  }
 }
 const slab=deck.lib.get('Build_Foundation_Concrete_8x1_C',['4047']);
 for(let x=1384;x<=1448;x+=8)for(let y=132;y<=164;y+=8)deck.add(slab,[x,y,175.5]);
 deck.add(deck.lib.get('Build_PowerPoleMk1_C',['10013','2475']),[1442,130,176]);
 issue(base,'Bents',a,[9,5,10]);
 issue(deck,'Deck',b,[9,5,3]);
}
if(process.argv[1]===fileURLToPath(import.meta.url))build();
