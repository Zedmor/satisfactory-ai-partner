import {parseSave,cls,leaf,placedInstance,posM} from '../planner/savelib.mjs';
const s=parseSave(process.argv[2]),lw=s.objs.find(o=>cls(o)==='FGLightweightBuildableSubsystem')

import fs from 'node:fs';import {createHash} from 'node:crypto';import {basename} from 'node:path';import {fileURLToPath} from 'node:url';import assert from 'node:assert/strict'
const dir=fileURLToPath(new URL('../planner/runs/o2/commission/',import.meta.url))
const read=k=>JSON.parse(fs.readFileSync(dir+k+'.json'))
const total={},kits=[],names=new Set()
const trace=read('main-trace'),main=read('main')
const path=[main.start,...trace,main.end]
const length=path.slice(1).reduce((s,p,i)=>s+Math.hypot(...p.map((x,j)=>x-path[i][j])),0)
assert.equal(s.header.sessionName,'test')
const ids=read("connected-dry").slice(0,10).map(q=>q.name)
for(const [i,id] of ids.entries()){
 const actor=s.objs.find(o=>leaf(o.instanceName)===id)
 const port=i===0?'FGPipeConnectionFactory':i===9?'ConnectionAny1':'PipelineConnection1'
 const c=s.byName.get(actor.instanceName+'.'+port),link=c.properties.mConnectedComponent.value.pathName
 assert.equal(link.split('.').at(-2),ids[i===9?8:i+1])
 assert.equal(s.byName.get(link).properties.mConnectedComponent.value.pathName,c.instanceName)
 console.log(id,posM(actor),link.split('.').at(-2))
}
for(const k of ['west','cross','shore','arm','line','joints']){
 const q=read('placed-'+k),m=read(k)
 const n=lw.specialProperties.buildables.flatMap(t=>t.instances.filter(i=>placedInstance(i)&&leaf(i.blueprintProxy?.pathName)===q.proxy)).length+
 s.objs.filter(o=>leaf(o.properties?.mBlueprintProxy?.value?.pathName)===q.proxy).length
 assert.equal(n,m.entities)
 assert(!names.has(q.proxy));names.add(q.proxy)
 assert.deepEqual(q.charged,m.cost)
 for(const [key,value] of Object.entries(q.charged))total[key]=(total[key]||0)+value
 kits.push({id:k,name:m.name,pose:q.pose,count:n})
}
assert.equal(kits.reduce((s,k)=>s+k.count,0),49)
assert.deepEqual(total,{Desc_Cement_C:65,Desc_SteelPlate_C:42,Desc_CopperSheet_C:68})
const receipt={save:basename(process.argv[2]),hash:createHash('sha256').update(fs.readFileSync(process.argv[2])).digest('hex'),kits,ids,total,length}
console.log({length,total})
if(process.argv[3]==='--issue')fs.writeFileSync(dir+'verified-main.json',JSON.stringify(receipt,null,2))
