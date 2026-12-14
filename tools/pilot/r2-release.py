"""Reconcile the R2 planning estimate with native build receipts and the surveyed tie-in."""
from collections import Counter
from pathlib import Path
import json
from math import dist

root=Path(__file__).resolve().parents[1]/'planner/runs/r2'
def read(n):return json.loads((root/(n+'.json')).read_text())
def write(n,a):(root/(n+'.json')).write_text(json.dumps(a,indent=1,ensure_ascii=False)+'\n')
def need(ok):
    if not ok:raise ValueError('R2 native receipt mismatch')
base='production/F-R2/'

hall=read('commission/core')
saved=read('commission/r2-asbuilt')
need(sum(s['objects'] for s in saved['stamps'])==328)
pj=read('project')
if pj['library']['dir']!='installed' and not (root/'commission/estimate.json').exists():
    write('commission/estimate',pj)
    (root/'commission/estimate.md').write_bytes((root/'project.md').read_bytes())
pj=read('commission/estimate')
site,link=pj['packages']
stage,=pj['stages']
names='Cement SteelPlate HighSpeedWire IronPlate Wire Cable SteelPipe Silica Plastic ModularFrame QuartzCrystal Motor IronRod IronPlateReinforced Rotor'.split()
lookup=dict(zip(['Desc_'+s+'_C' for s in names],['Concrete','Steel Beam','Quickwire','Iron Plate','Wire','Cable','Steel Pipe','Silica','Plastic','Modular Frame','Quartz Crystal','Motor','Iron Rod','Reinforced Iron Plate','Rotor']))
items=Counter()
library=[]
files=[]
groups=[]
folder=root/'installed'
folder.mkdir(exist_ok=True)
def record(name,key,path,kind,tiles,size,cost):
    paid=read('commission/placed-'+key)
    need(paid['name']==name and paid['delta']==cost and any(s['name']==name and s['cost']==cost for s in saved['stamps']))
    for ext in ('.sbp','.sbpcfg'):
        f=folder/(name+ext)
        src='../'+path+ext
        if not f.exists():f.symlink_to(src)
        need(f.resolve()==(root/(path+ext)).resolve())
    files.append(path+'.sbp')
    bom={lookup[k]:n for k,n in cost.items()}
    items.update(bom)
    ident='B%02d'%(1+len(library))
    library.append(dict(id=ident,name=name,file=name+'.sbp',kind=kind,sizeM=size,placements=1,uses=[dict(site=site['id'],tiles=tiles,placements=1)],bom=bom))
    groups.append(dict(id=ident,name=name,count=1,tiles=tiles))
bridge=read('commission/bridge')
for key,m,kind,size in [('Core',hall,'R2 computer hall',[104,40,13]),('Bridge',bridge,'Guarded terrace and bridge',[40,40,5])]:
    record(m['name'],key,m['bp'],kind,[key],size,m['cost'])
need(saved['connections']==dict(sockets=118,wires=7,routes=12) and saved['grid'])
feed=read('commission/feeder')
need(feed['cable']==3 and feed['source'].endswith('2147434451') and feed['dest'].endswith('2146348435'))
ends=[[637.39348,-715.33539,130.40474],[689.5,-677,165]]
pj['library']=dict(blueprints=2,placements=2,dir='installed',list=library,bom=dict(items),note='Two installed stamps. The power connection used three additional cables.')
pj['meta']['name']='R2 · Computer production above E1'
pj['meta']['save'].update(file=saved['source'],saved=saved['saved'])
site.update(tiles=2,bom=dict(items),blueprints=groups,bomSource='Game construction receipts',what='3.5 computers/min installed. Material supply is intermittent.')
site['files'].update(blueprints=files,layout=base+'layout-field.json')
site['files'].pop('manifest',None)
site['files']['drawings'].insert(0,'site-cad/R2.png')
site['files']['dxf'].insert(0,'site-cad/R2.dxf')
for kind,ext in [('drawings','png'),('dxf','dxf')]:
    study='site-cad/O2-survey.'+ext
    if (root/study).exists():
        site['files'][kind].append(study)
site['asBuilt']['note']='E1 +158 m roof. Access via the bridge from C2 at (832, −700, 160). Check vegetation and walk route.'
site['serviceWalk']=dict(pads=[],members=[dict(**v,role='truss' if i<20 else 'rail') for i,v in enumerate(bridge['members'])],path=[dict(**v,yaw=v['angle']) for v in bridge['path']])
link.update(fieldRoute=True,points=ends,ends=ends,lengthM=round(dist(*ends),2),what='West feeder to R2',bom={'Cable':3},bomSource='Power line receipt',handBuilt='Circuit 3')
items.update(link['bom'])
note='Circuit 3 west feeder. At connection the circuit had 413 MW spare. The two machines and four lights require about 77 MW. Allow 96 MW.'
pj['bom'].update(total=dict(items),items=len(items),note='Native costs including field feeder. Existing E1 roof reused.')
pj['summary'].update(tiles=2,handPlaced=1)
power=pj['summary']['power']
power.update(tieIn=ends[0],note=note,totalDemandMW=76.6,requiredMW=95.8,withSwitchedMW=76.6,marginPct=82.8)
power['demandMW']['F-R2']=76.6
pj['summary']['grid']['note']=note
site['powerMW']=76.6
stage.update(bom=dict(items),cumulative=dict(items),stock=dict(covered=True,short={},forCrafts={},eta={},inMachines={},crafts=[],mine=[],note='Installed and paid'))
stage['power'].update(demandMW=76.6,grid=pj['summary']['grid'],note=note)
for t in stage['tasks']+site['tasks']:
    if t['kind']=='fill':
        t.pop('check',None)
        n={'Plastic':80,'Circuit Board':100,'Cable':163}[t['item']]
        t.update(amount=n,note='First issue only',text=f"Loaded {n} {t['item']} into {t['tag']}. Check rolling replenishment.")
layout=read(base+'layout')
f,=layout['floors']
for w in f['walls']:
    if w['kind']=='door' and w['side']!='E': w['kind']='concrete'
    if w['kind']=='window':
        if w['z0']==8:w['kind']='concrete'
        elif w['side']=='W' and w['a0']==24:w['kind']='opening'
need(sum(w['kind']=='window' for w in f['walls'])==hall['glazing']==17)
need(sum(w['kind']=='door' for w in f['walls'])==1)
f['power']['poles'][0]['y']=27
f['signs'][0].update(text='R2 COMPUTER 3.5/MIN',label='MN-101 + 102')
for n,(m,s) in enumerate(zip([m for m in f['machines'] if m['role']=='storage'],f['signs'][1:])):
    s.update(text=m['tag']+' '+m['item'].upper(),label=['28/MIN','14/MIN','56/MIN','R1 / E1'][n])
write(base+'layout-field',layout)
write('project',pj)
text=['# R2 · Computer production above E1','',f"Verified 328 elements in {saved['source']} · {saved['saved']}",'',
      '[Installed plan](site-cad/R2.png) · [DXF](site-cad/R2.dxf) · [View from north](commission/r2-overview.png)','',
      'From C2 at (832, −700, 160), cross the truss bridge west onto the existing E1 roof. Walk the route and remove the tree protruding through the roof.',
      '',note,'','## Material route','',
      'Computer capacity is 3.5/min at two 70% manufacturers. The pilot moves measured lots between sites. Belts and lifts inside the hall are physical.',
      '[HUB warning](commission/r2-lobby.png) · [R2 intake signs](commission/r2-inputs.png). BIN counts storage. IN sums both manufacturers. SENT counts shipments to R1 since worker startup.',
      '[O2 upstream survey](site-cad/O2-survey.png) · [Survey DXF](site-cad/O2-survey.dxf). Proposed supply only. Verify node clearances, power and fuel outlet before building.',
      'At full production ST-101 needs 28 cable, ST-102 needs 14 circuit boards and ST-103 needs 56 plastic per factory minute. The existing stock is a temporary source. ST-104 ships to R1 ST-103.',
      '','## Paid materials','']+[f'- {n} {k}' for k,n in sorted(items.items())]
(root/'project.md').write_text('\n'.join(text)+'\n')
print(items)
