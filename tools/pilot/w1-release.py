"""Publish W1 from native charges, measured linework and the accepted save."""
import json
from collections import Counter
from pathlib import Path
from math import dist

root=Path(__file__).resolve().parents[1]/'planner/runs/w1'
def read(key):
    return json.loads((root/(key+'.json')).read_bytes())
def receipt(key):
    return read('commission/'+key)
def check(ok):
    if not ok: raise ValueError("W1 evidence does not match this release")
report=receipt('w1-asbuilt')
check(len(report['grid'])==3 and sum(x['objects']for x in report['stamps'])==1046)
estimate=root/'commission/estimate.json'
if not estimate.exists():
    check(read('project')['library'].get('dir')!='installed')
    estimate.write_bytes((root/'project.json').read_bytes())
pj=receipt('estimate')
site,link=pj['packages']
stage,=pj['stages']
names=dict(zip('Cement SteelPlate HighSpeedWire IronPlate Wire Cable SteelPipe Silica ModularFrame QuartzCrystal Motor IronRod IronPlateReinforced Rotor SteelPlateReinforced'.split(),
 ['Concrete','Steel Beam','Quickwire','Iron Plate','Wire','Cable','Steel Pipe','Silica','Modular Frame','Quartz Crystal','Motor','Iron Rod','Reinforced Iron Plate','Rotor','Encased Industrial Beam']))
def bom(cost):
    return {('Portable Miner' if key=='BP_ItemDescriptorPortableMiner_C' else names[key[5:-2]]):n for key,n in cost.items()}
total=Counter()
folder=root/'installed'
folder.mkdir(exist_ok=True)
library=[]
files=[]
groups=[]
structure=dict(members=[],pads=[])
for i,(key,kind,size) in enumerate([('Grid','Feeder',[40,136,72]),('Frame','Support',[40,240,24]),('Hall','Wiring',[240,40,16]),('Feed','Ore conveyor',[88,72,28])],1):
    m=receipt(key.lower())
    name=m['name']
    check(m['cost']==receipt('placed-'+key)['charged']==report['stamps'][i-1]['cost'] and name==report['stamps'][i-1]['name'])
    for ext in ['.sbp','.sbpcfg']:
        src=m['bp']+ext
        a=folder/(name+ext)
        if not a.exists():a.symlink_to('../'+src)
        check(a.resolve(strict=True)==(root/src).resolve(strict=True))
    files.append(m['bp']+'.sbp')
    cost=bom(m['cost'])
    total.update(cost)
    for k in structure: structure[k].extend(m.get(k,[]))
    ident=f'B{i:02d}'
    library.append(dict(id=ident,name=name,file=name+'.sbp',kind=kind,sizeM=size,placements=1,uses=[dict(site=site['id'],tiles=[key],placements=1)],bom=cost))
    groups.append(dict(id=ident,name=name,count=1,tiles=[key]))
pj['library']=dict(blueprints=4,placements=4,dir='installed',list=library,bom=dict(total),note='Four paid placements. The miner and three field spans are separate. The 89 window panels are deferred.')
pj['meta']['save'].update(file=report['source'],saved=report['saved'])
mine,feed,grid=map(receipt,['miner','feed','grid'])
total.update(bom(mine['cost']))
def xyz(t):return [t[k]/100 for k in 'xyz']
poles=grid['poles']
hall=xyz(receipt('wire-hall')['end'])
points=poles[:-1]+[hall]
branch=dist(*poles[-2:])
cable=sum(receipt('wire-'+k)['cost']['Desc_Cable_C'] for k in ['source','miner','hall'])
check(cable==6)
link.update(points=points,ends=[points[0],hall],fieldRoute=True,what='P1 quartz branch to W1 and miner 513',lengthM=round(sum(map(dist,points,points[1:]))+branch,2),bom={'Cable':cable},bomSource='Three field receipts',handBuilt='Three tie-ins to circuit 3')
site.update(tiles=4,glazingDeferred=True,bom=dict(total),blueprints=groups,bomSource='Four placements and Mk.2 miner',what='From ore and pipe to 5 Automated Wiring/min at design rate.',serviceWalk=structure)
site['mine']=dict(name=mine['actor']['name'],xyz=xyz(mine['actor']['xyz']),line=feed['checked'],socket=feed['start'],end=feed['end'],poles=poles)
site['asBuilt']['note']='W1 at (1564, 16, 168), yaw 90°. ST-101 accepts ore, ST-102 takes pipe, ST-103 dispatches wiring. Glazing is deferred. Machine rates are design values.'
site['files']['blueprints']=files
site.pop('fill',None)
site['fieldNote']='The frame sits on 32 surveyed footings. Keep to the west aisle. Rock intrudes at the northeast corner. Stairs and 89 window panels remain unbuilt.'
for img in ('w1-interior','w1-east','w1-north','w1-rock'):
    file='commission/'+img+'.png'
    if (root/file).exists():site['files']['drawings'].append(file)
if (root/'site-cad/W1.png').exists():
    site['files']['drawings'].insert(0,'site-cad/W1.png')
    site['files']['dxf'].insert(0,'site-cad/W1.dxf')
total.update(link['bom'])
pj['bom'].update(total=dict(total),items=len(total),note='Paid in the game. Starter pipe, future access and glazing excluded.')
pj['summary'].update(tiles=4,handPlaced=4)
note='Circuit 3 via P1. Allow 105.6 MW for production, 15 MW for extraction and a 20 MW lighting allowance. Reserve 176 MW with margin. The 180 MW allocation is a design limit.'
power=pj['summary']['power']
power['demandMW']['Miner 513']=15
power['demandMW']['10 lights (allowance)']=20
power.update(totalDemandMW=140.6,withSwitchedMW=140.6,requiredMW=175.75,marginPct=28.02,note=note)
pj['summary']['grid']['note']=note
stage.update(bom=dict(total),cumulative=dict(total),stock=dict(covered=True,short={},forCrafts={},eta={},inMachines={},crafts=[],mine=[],note='Installed and paid'))
stage['power'].update(demandMW=140.6,note=note,grid=pj['summary']['grid'])
check(receipt('pipe-first')['moved']==120)
for row in site['docks']['input']:
    copper=row['tag']=='ST-101'
    message='176 m surveyed belt with two lifts from node 513.' if copper else 'Initial load of 120 steel pipes. Foreman refills from the surplus pipe constructor.'
    row.update(stock=0 if copper else 120,note=message)
    site['facts']['external'][row['item']].update(note=message,stock=row['stock'])
for t in site['tasks']+stage['tasks']:
    t.pop('check',None)
    t.update(amount=0 if t['tag']=='ST-101' else 120,text=site['facts']['external'][t['item']]['note'])
(root/'project.json').write_text(json.dumps(pj,indent=1,ensure_ascii=False)+'\n')
(root/'project.md').write_text('# W1 · Eastern copper and wiring\n\n'+site['asBuilt']['note']+'\n\n'+note+'\n\n## Construction ledger\n\n'+'\n'.join(f'- {k} × {n}'for k,n in sorted(total.items()))+'\n')
print(dict(total))
