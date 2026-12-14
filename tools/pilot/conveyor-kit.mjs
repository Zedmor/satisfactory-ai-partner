// A series of native Mk.3 belt segments and structural beams in world metres.
import * as K from '../planner/bp-kit.mjs';
import {ROOT} from '../planner/savelib.mjs';
import {pipeSpline,setPipeSpline} from '../planner/pipe-spline.mjs';
import assert from 'node:assert/strict';

export function conveyorKit(folder,origin,start,yaw,seq,tier=3) {
  const src=folder+'../hm1-live/HUB-Mk2-ASSEMBLED';
  const base=K.loadBlueprint(src+'.sbp',src+'.sbpcfg');
  const lib=new K.TemplateLib(ROOT+'/downloads',['10412','4047','11103','10013','10327','2475','2654']);
  const fac=new K.Factory(seq),objects=[],pads=[],members=[],runs=[];
  const entity=base.objects.find(o=>K.short(o.typePath)==='Build_Beam_C');
  const beam={cls:'Build_Beam_C',entity,comps:base.objects.filter(o=>o.parentEntityName===entity.instanceName)};
  const foot=lib.get('Build_Foundation_Concrete_8x4_C',['10412']),small=lib.get('Build_PillarBase_C',['11103']);
  assert([1,2,3,4].includes(tier));
  const sources=['10013','10327','2475','2654'];
  const belt=lib.get('Build_ConveyorBeltMk'+tier+'_C',sources,o=>o.properties.mSplineData.values.length===2);
  const merge=lib.get('Build_ConveyorAttachmentMerger_C',['10013','10327','2475']);
  function add(t,p,r=K.quatYaw(0)){
   const h=fac.clone(t,K.mul(K.sub(p,origin),100),r);
   delete h.e.properties.mBuildTimeStamp;
   objects.push(...h.all);return h;
  }
  function steel(a,b,role){
   const d=K.sub(b,a),n=Math.ceil(K.len(d)/31.97),u=K.unit(d);
   const v=K.unit(K.cross(Math.abs(u[2])>.99?[0,1,0]:[0,0,1],u));
   assert(n>0);
   for(let i=0;i<n;i++){
    const p=K.add(a,K.mul(d,i/n)),q=K.add(a,K.mul(d,(i+1)/n));
    const {e}=add(beam,p,K.quatFromAxes(u,v));
    e.properties.mLength.value=100*K.len(d)/n;
    members.push({p,q,role});
   }
  }
  let last,tip=start,forward=K.rot2(yaw,[1,0,0]);
  forward=[forward[0],forward[1],0];
  const line=[],checked=[];
  let length=0,maxGrade=0;
  function run(sp){
   const h=add(belt,tip);
   const pts=sp.points;
   const v=K.unit(pts[0].leave);
   assert(K.dot(v,forward)>.9999,'Tangent at '+tip);
   assert(K.len(pts[0].loc)<.01);
   if(last)K.connect(last,'ConveyorAny1',h,'ConveyorAny0');
   setPipeSpline(h,sp);
   let metres=0;
   const first=tip;
   for(let j=1;j<pts.length;j++){
    const a=pts[j-1],b=pts[j];
    const n=Math.max(12,Math.ceil(K.len(K.sub(a.loc,b.loc))/32));
    for(let i=0;i<=n;i++){
     const t=i/n,u=t*t,w=u*t;
     const p=a.loc.map((x,k)=>first[k]+((2*w-3*u+1)*x+(w-2*u+t)*a.leave[k]+(3*u-2*w)*b.loc[k]+(w-u)*b.arrive[k])/100);
     const d=K.sub(p,tip);
     if(K.len(d)>1e-6){
      metres+=K.len(d);maxGrade=Math.max(maxGrade,Math.abs(d[2])/Math.hypot(d[0],d[1]));
     }
     if(!checked.length||K.len(K.sub(p,checked.at(-1)))>=.7)checked.push(p);
     if(!i||i===n||n<=12)line.push(p);
     tip=p;
    }
   }
   length+=metres;
   assert(metres>=1&&metres<=56);
   forward=K.unit(pts.at(-1).arrive);last=h;
   runs.push({from:first,to:tip,metres});
  }
  function poly(points){
   run(pipeSpline([tip,...points].map(p=>K.mul(K.sub(p,tip),100)),2,4*Math.tan(Math.PI/8)));
  }
  // Grades in order of travel. Use the derivative at each knot, in dz/dy.
  function gradeY(knots){
    const X=tip[0];
    run({points:knots.map(([y,e,s],i)=>{
      const vec=n=>[0,n*100,n*100*s];
      return {loc:K.mul(K.sub([X,y,e],tip),100),arrive:vec(i?y-knots[i-1][0]:.01),
              leave:vec(i<knots.length-1?knots[i+1][0]-y:.01)};
    })});
  }
  function lift(z,yawOut) {
    const dz=z-tip[2],first=tip;
    assert(Math.abs(dz)>=4 && Math.abs(dz)<=48 && Math.abs(forward[2])<.001);
    const tpl=lib.get('Build_ConveyorLiftMk'+tier+'_C',sources,o=>o.properties.mTopTransform?.value?.properties?.Rotation && !o.properties.mIsReversed && !o.properties.mIsBeltUsingInputRotation);
    const face=K.ang(K.mul(forward,-1));
    const h=add(tpl,tip,K.quatYaw(face));
    const t=h.e.properties.mTopTransform.value;
    t.properties={Rotation:{...t.properties.Rotation,value:K.quatYaw(yawOut-face)},Translation:K.vecStruct('Translation',[0,0,dz*100])};
    if(last)K.connect(last,'ConveyorAny1',h,'ConveyorAny0');
    last=h;
    const n=Math.ceil(Math.abs(dz)/.65);
    for(let i=0;i<=n;i++)checked.push([tip[0],tip[1],tip[2]+dz*i/n]);
    tip=[first[0],first[1],z];line.push(first,tip);
    length+=Math.abs(dz);
    runs.push({from:first,to:tip,metres:Math.abs(dz),lift:true,face,yawOut});
    const v=K.rot2(yawOut,[1,0,0]);forward=[v[0],v[1],0];
  }
  // Start a separate run within a single blueprint and ID namespace.
  function branch(point,angle) {
    last=undefined;tip=point;
    const v=K.rot2(angle,[1,0,0]);forward=[v[0],v[1],0];
  }
  return {base,lib,objects,pads,members,runs,foot,small,merge,add,steel,poly,lift,run,gradeY,forward,line,checked,branch,
          finish:()=>({tip,last,maxGrade,length})};
}
