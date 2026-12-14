// Verify the P1 roof extension by native save transforms and paid build receipts.
import {parseSave,cls,leaf,placedInstance,saveTime} from '../planner/savelib.mjs';
import fs from 'node:fs';
import assert from 'node:assert/strict';
const root=new URL('../planner/runs/p1/commission/',import.meta.url);
const s=parseSave(process.argv[2]);
assert.equal(s.header.sessionName,'test');
const lw=s.objs.find(o=>cls(o)==='FGLightweightBuildableSubsystem').specialProperties.buildables;
const objects=lw.flatMap(t=>t.instances.filter(placedInstance).map(i=>({type:leaf(t.typeReference.pathName),...i.transform})));
const pieces=[],paid={},seen=new Set();
for(const tag of ['south-refuge','south-refuge2',...Array.from({length:10},(_,i)=>'rail-'+i)]){
 const {result,before,after,holo}=JSON.parse(fs.readFileSync(new URL(tag+'.json',root)));
 const railing=tag.startsWith('rail');
 const type=railing?'Build_Railing_01_C':'Build_Foundation_Concrete_8x1_C';
 const item=railing?'Desc_IronRod_C':'Desc_Cement_C';
 assert.equal(result.state,'built');
 assert.deepEqual(holo.loc,result.position_cm);
 const {x,y,z}=holo.loc;
 const m=objects.filter(o=>o.type===type&&Math.hypot(o.translation.x-x,o.translation.y-y,o.translation.z-z)<1);
 assert.equal(m.length,1,tag);
 assert(!seen.has(m[0]));seen.add(m[0]);
 const q=m[0].rotation;
 const yaw=2*Math.atan2(q.z,q.w)*180/Math.PI;
 assert(Math.abs(Math.sin((yaw-holo.yaw)*Math.PI/180))<.01);
 const qty=before[item]-(after[item]||0);
 assert.equal(qty,railing?2:7);
 paid[item]=(paid[item]||0)+qty;
 pieces.push({tag,x:x/100,y:y/100,z:z/100,yaw:holo.yaw,type});
}
const verified={time:saveTime(s.header.saveDateTime),pieces,paid};
console.log(verified.time,paid,pieces.length);
fs.writeFileSync(new URL('landing-verified.json',root),JSON.stringify(verified,null,2)+'\n');
