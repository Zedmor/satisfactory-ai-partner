// Reissue omitted window rows from the builder against each saved shell.
// No connection to the game. A field clearance preview is still required.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData, parseSave, cls, leaf, placedInstance} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import fs from 'node:fs';
import assert from 'node:assert/strict';

const root=fileURLToPath(new URL('../planner/runs/',import.meta.url));
const output=root+'phase4/glazing/';
const file=process.argv[2];
const installed=process.argv.includes('--installed');
const sha=()=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const hash=sha(),world=parseSave(file);
assert.equal(world.header.sessionName,'test');
const lite=world.objs.find(o=>cls(o)==='FGLightweightBuildableSubsystem').specialProperties.buildables;
const walls=[];
const glass='Build_Wall_Concrete_8x4_Window_01_C';
for(const type of lite){
 const kind=leaf(type.typeReference.pathName);
 if(!kind.includes('Wall'))continue;
 for(const o of type.instances){
  if(!placedInstance(o))continue;
  walls.push({kind,proxy:leaf(o.blueprintProxy?.pathName),xyz:K.mul(K.tr(o),.01),rotation:o.transform.rotation});
 }
}
const refs={},buildings=loadGameData().gameData.buildings;
const halls=[];
const load=base=>K.loadBlueprint(base+'.sbp',base+'.sbpcfg');
const posKey=p=>p.map(x=>Math.round(x*100)).join(',');
const classOf=o=>K.short(o.typePath);
const match=(a,b)=>Math.abs(a.x*b.x+a.y*b.y+a.z*b.z+a.w*b.w)>.99999;
fs.mkdirSync(output,{recursive:true});
for(const [site,folder,part,receipt,origin,dims] of [
 ['T1','t1-propulsion','works','placed',[728,816,160],[10,6,3]],
 ['T2','t1-propulsion','t2/works','t2/placed-works',[728,750,160],[10,6,3]],
 ['N3','n3','works','placed-HUB-P1-N3-Works',[888,884,136],[15,5,3]],
 ['C7','c7-cubes','Hall','placed-Hall',[1416,96,176],[7,4,2]]
]){
 const dir=root+folder+'/';
 const read=key=>JSON.parse(fs.readFileSync(dir+'commission/'+key+'.json'));
 const stamp=read(part),built=read(receipt);
 const placement=installed?JSON.parse(fs.readFileSync(output+site+'-placed.json')):null;
 assert.equal(stamp.name,built.stamp);
 assert.deepEqual(stamp.cost,built.charged);
 const full=load(dir+'production/F-'+site+'/bp/F-'+site+'-Mk2-ASSEMBLED');
 refs[site]=full;
 const frame=walls.filter(x=>x.proxy===built.proxy);
 const original=full.objects.filter(o=>o.transform&&classOf(o).includes('Wall'));
 const panels=original.filter(o=>classOf(o)===glass);
 assert.equal(frame.length,original.length-panels.length,site+' shell');
 const keys=new Set(panels.map(o=>o.instanceName)),elevations=[],seen=new Set();
 for(const o of original){
  const kind=classOf(o),xyz=K.add(origin,K.mul(K.tr(o),.01));
  const [x,y,z]=K.sub(xyz,origin);
  const side=Math.abs(y)===dims[1]*4?(y<0?'N':'S'):Math.abs(x)===dims[0]*4?(x<0?'W':'E'):null;
  assert(side&&z>=0,site+' perimeter');
  const key=posKey(xyz);
  assert(!seen.has(key));seen.add(key);
  const hits=walls.filter(w=>posKey(w.xyz)===key);
  if(kind===glass){
   if(installed){
    assert.equal(hits.length,1,site+' expected one installed panel '+key);
    const [hit]=hits;
    assert(hit.proxy===placement.proxy&&hit.kind===glass&&match(hit.rotation,o.transform.rotation),site+' panel mismatch '+key);
   }else assert.equal(hits.length,0,site+' occupied '+key);
   assert(z+4<=dims[2]*4);
  }else{
   assert(hits.some(w=>w.proxy===built.proxy&&w.kind===kind&&match(w.rotation,o.transform.rotation)),site+' missing wall '+key);
  }
  elevations.push({xyz,side,z,kind,along:side==='N'||side==='S'?x:y,window:kind===glass});
 }
 const objects=full.objects.filter(o=>keys.has(o.parentEntityName||o.instanceName));
 const name='HUB-P4-'+site+'-Windows';
 const bp=K.makeBlueprint(full,name,objects,dims,site+' / Window infill only. Match the surveyed floor centre, yaw 0. Do not restamp the hall.');
 bp.header.itemCosts=stampCost(objects,buildings,{loaded:Object.keys(refs),bps:refs});
 K.fixStructSizes(objects,bp.header.saveVersion);
 if(!installed)K.writeBlueprint(bp,output,name);
 const copy=load(output+name);
 assert.deepEqual(K.checkReferences(copy.objects).errors,[]);
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 const cost=Object.fromEntries(copy.header.itemCosts.map(([r,n])=>[K.short(r.pathName),n]));
 assert.deepEqual(cost,{Desc_Silica_C:panels.length*2});
 if(installed){
  const intent=JSON.parse(fs.readFileSync(output+site+'-sent.json'));
  const proxy=world.objs.filter(o=>cls(o)==='FGBlueprintProxy'&&o.properties.mBlueprintName?.value?.value===name);
  assert.equal(proxy.length,1,site+' proxy count');
  assert.equal(leaf(proxy[0].instanceName),placement.proxy);
  assert.equal(placement.stamp,name);
  assert.equal(intent.name,name);
  assert.equal(intent.sha,createHash('sha256').update(fs.readFileSync(output+name+'.sbp'))
      .update(fs.readFileSync(output+name+'.sbpcfg')).digest('hex'));
  assert.deepEqual(placement.charged,cost);
  assert.deepEqual(intent.cost,cost);
  assert.equal(intent.before-placement.after,cost.Desc_Silica_C);
  assert.equal(walls.filter(w=>w.proxy===placement.proxy).length,panels.length);
  assert(K.len(K.sub(K.tr(proxy[0]),K.mul(placement.pose.slice(0,3),100)))<1);
  assert(Number(world.header.saveDateTime)/1000>placement.at,site+' older save');
 }
 const saved=copy.objects.filter(o=>o.transform);
 assert.equal(saved.length,panels.length);
 for(const [i,o] of saved.entries()){
  assert.equal(classOf(o),glass);
  assert.deepEqual(K.tr(o),K.tr(panels[i]));
  assert(match(o.transform.rotation,panels[i].transform.rotation));
 }
 halls.push({site,name,origin,dims,yaw:0,panels:saved.length,cost,elevations,proxy:built.proxy,placement:placement??undefined});
 console.log(site,frame.length,'existing walls,',saved.length,'infill panels,',cost.Desc_Silica_C,'silica');
}
assert.equal(sha(),hash);
fs.writeFileSync(output+(installed?'asbuilt':'infill')+'.json',JSON.stringify({hash,halls},null,1)+'\n');
