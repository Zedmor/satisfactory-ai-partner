// L2 first bidirectional freight district. New independent track avoids an unsafe turnout on the live coal line.
import * as K from '../planner/bp-kit.mjs';
import {loadGameData,ROOT} from '../planner/savelib.mjs';
import {stampCost} from '../planner/blueprint-cost.mjs';
import fs from 'node:fs';
import path from 'node:path';
import assert from 'node:assert/strict';
const folder=path.resolve(process.argv[2]), input=JSON.parse(fs.readFileSync(path.join(folder,'alignment.json')));
const {tracks,piers}=input;
assert(input.radius>40&&input.gap>3&&input.grade<.1);
const lib=new K.TemplateLib(path.join(ROOT,'downloads'),['10013','10327','2475','2654','4047','10412','11103','11423','11488']);
const fac=new K.Factory(1945000000);
const gd=loadGameData().gameData;
const base=K.loadBlueprint(path.join(folder,'../hm1-live/HUB-Mk2-ASSEMBLED.sbp'),path.join(folder,'../hm1-live/HUB-Mk2-ASSEMBLED.sbpcfg'));
const v=([x,y,z])=>({x,y,z});
const cm=a=>K.mul(a,100);
const cls=o=>K.short(o.typePath);
const template=(o,b)=>({entity:o,cls:cls(o),comps:b.objects.filter(c=>c.parentEntityName===o.instanceName)});
const beam=template(base.objects.find(o=>cls(o)==='Build_Beam_C'),base);
const deck=template(base.objects.find(o=>cls(o)==='Build_Foundation_Concrete_8x1_C'),base);
const foot=lib.get('Build_Foundation_Concrete_8x4_C',['10412']);
const tpl=lib.get('Build_RailroadTrack_C',['11423'],o=>o.properties.mSplineData.values.length===2);
const amounts={};
function issue(name,objects,dims,origin,desc) {
 const bp=K.makeBlueprint(base,name,objects,dims,desc);
 for(const o of objects)if(o.properties)delete o.properties.mBuildTimeStamp;
 bp.header.itemCosts=stampCost(objects,gd.buildings,lib);
 K.fixStructSizes(objects,bp.header.saveVersion);
 const w=K.writeBlueprint(bp,folder,name);
 const copy=K.loadBlueprint(w.sbp,w.cfg,name);
 const check=K.checkReferences(copy.objects);
 assert.deepEqual(check.errors,[]);
 assert.deepEqual(copy.header.itemCosts,bp.header.itemCosts);
 assert.equal(objects.length,copy.objects.length);
 const cost=Object.fromEntries(copy.header.itemCosts.map(([o,n])=>[K.short(o.pathName),n]));
 console.log(name,objects.length,JSON.stringify(cost),JSON.stringify(check.stats));
 amounts[name]={cost,origin,dims};
}
const rail=[],supports=[],origin=[1200,-136,80],loc=p=>cm(K.sub(p,origin));
function member(a,b) {
 const d=K.sub(b,a),n=Math.ceil(K.len(d)/31.99);
 for(let i=0;i<n;i++){
  const ex=K.unit(d),ey=K.unit(K.cross(Math.abs(ex[2])>.99?[1,0,0]:[0,0,1],ex));
  const h=fac.clone(beam,loc(K.add(a,K.mul(d,i/n))),K.quatFromAxes(ex,ey));
  h.e.properties.mLength.value=K.len(d)*100/n;
  supports.push(...h.all);
 }
}
function tower(x,y,z,bottom,angle){
 const c=Math.cos(angle*Math.PI/180),s=Math.sin(angle*Math.PI/180);
 const at=(off,h)=>[x+c*off,y+s*off,h];
 const pad=Math.floor(bottom)-1;
 supports.push(...fac.clone(foot,loc([x,y,pad]),K.quatYaw(angle)).all);
 const h0=pad+2;
 for(const k of [-3,3])member(at(k,h0),at(k,z-.38));
 const n=Math.ceil((z-h0)/16);
 for(let i=0;i<n;i++){
  const k=i%2?-3:3;
  member(at(k,h0+(z-h0)*i/n),at(-k,h0+(z-h0)*(i+1)/n-.38));
 }
 member(at(-8,z-.35),at(8,z-.35));
}
for(const p of piers)tower(...p);
const sub=lib.object('11103',o=>o.parentEntityName===K.RAIL_SUBSYSTEM);
sub.instanceName=K.RAIL_SUBSYSTEM+'.FGPowerConnectionComponent_'+fac.seq++;
sub.properties={mHiddenConnections:K.objArrayProp('mHiddenConnections',[])};
rail.push(sub);
function terminal(at,yaw,floor) {
 let prev=null;
 const dir=[Math.cos(yaw*Math.PI/180),Math.sin(yaw*Math.PI/180),0];
 for(let i=0;i<3;i++){
  const p=K.add(at,K.mul(dir,-40+16*i));
  for(let u of [-4,4])for(let w of [-4,4]){
   const xyz=K.add(K.add(p,K.mul(dir,u)),[-dir[1]*w,dir[0]*w,-.5]);
   supports.push(...fac.clone(deck,loc(xyz)).all);
  }
  tower(...p,floor,yaw+90);
  const t=lib.get(i===0?'Build_TrainStation_C':'Build_TrainDockingStation_C',['11103']);
  const [h,tr]=fac.cloneGroup(t,lib.byName(t.id,t.entity.properties.mRailroadTrack.value.pathName),loc(p),K.quatYaw(yaw));
  h.e.properties.mRailroadTrack=K.objProp('mRailroadTrack',tr.e.instanceName);
  for(const c of t.comps){
    const mine=h.c[K.short(c.instanceName)],ref=c.properties.mRailroadTrackConnection?.value?.pathName;
    if(ref)mine.properties.mRailroadTrackConnection=K.objProp('mRailroadTrackConnection',tr.c[K.short(ref)].instanceName);
    if(c.properties.mHiddenConnections)K.hiddenLink(mine,sub);
  }
  K.emptyInventories(h);
  if(prev){
   K.linkTrack(prev.tr.c.TrackConnection0,tr.c.TrackConnection1);
   K.linkPlatforms(prev.h.c.PlatformConnection0,h.c.PlatformConnection1);
  }
  rail.push(...h.all,...tr.all);
  prev={h,tr};
 }
 return prev.tr.c.TrackConnection0;
}
const start=terminal(tracks[0][0][0],90,125),end=terminal(tracks[0].at(-1)[1],180,94);
assert.equal(sub.properties.mHiddenConnections.values.length,6);
for(const [index,track] of tracks.entries()){
 let prev=index===0?start:null;
 for(const [a,b,da,db] of track){
  const piece=fac.clone(tpl,loc(a));
  const [q,r]=piece.e.properties.mSplineData.values.map(o=>o.properties);
  q.Location.value=v([0,0,0]);r.Location.value=v(cm(K.sub(b,a)));
  q.ArriveTangent.value=q.LeaveTangent.value=v(cm(da));
  r.ArriveTangent.value=r.LeaveTangent.value=v(cm(db));
  if(prev)K.linkTrack(prev,piece.c.TrackConnection0);
  prev=piece.c.TrackConnection1;
  rail.push(...piece.all);
 }
 if(index===0)K.linkTrack(prev,end);
}
issue('HUB-L2-South',rail,[42,182,17],origin,'L2 P1 freight. Twin main lines and two bidirectional terminals. Remote field placement only.');
issue('HUB-L2-Piers',supports,[42,182,17],origin,'L2 truss piers, terminal slabs and beam crossheads. Field geometry for the south line only.');
const p1=path.join(folder,'../p1/production/F-P1/bp/F-P1-Mk2-ASSEMBLED');
const block=K.loadBlueprint(p1+'.sbp',p1+'.sbpcfg');
// In this issue the downstream ingot line takes priority over storage.
// Inspect the emitted binary, since the layout can describe a rule the
// blueprint generator has failed to transfer.
const sorters=block.objects.filter(o=>cls(o)==='Build_ConveyorAttachmentSplitterSmart_C');
assert.equal(sorters.length,1,'P1 needs its ingot overflow sorter');
const sorter=sorters[0];
const filters=sorter.properties.mSortRules.values.map(v=>v.properties)
 .sort((a,b)=>a.OutputIndex.value-b.OutputIndex.value).map(v=>K.short(v.ItemClass.value.pathName));
assert.deepEqual(filters,['Desc_Wildcard_C','Desc_Overflow_C','Desc_Overflow_C']);
const outputs=block.objects.filter(c=>c.parentEntityName===sorter.instanceName&&c.properties.mConnectedComponent)
 .map(c=>K.short(c.instanceName)).sort();
assert.deepEqual(outputs,['Input1','Output1','Output3']);
for(const o of block.objects.filter(o=>cls(o)?.startsWith('Build_ConveyorBelt'))){
 const pts=o.properties.mSplineData.values.map(r=>Object.values(r.properties.Location.value));
 const cm=pts.slice(1).reduce((s,q,i)=>s+K.len(K.sub(q,pts[i])),0);
 assert(cm>120,'Inspect short P1 belt '+o.instanceName);
}
const hall=JSON.parse(fs.readFileSync(path.join(folder,'../p1/production/F-P1/layout.json'))).meta.facility.world;
assert.deepEqual([hall.x,hall.y,hall.z,hall.yaw],[1340,536,132,0]);
issue('HUB-P1-Works',block.objects,[23,5,5],[hall.x,hall.y,hall.z],'P1 process block at 1340 536 132. Set on HUB-P1-Frame. External utilities required.');
fs.writeFileSync(path.join(folder,'issued.json'),JSON.stringify(amounts,null,1));
