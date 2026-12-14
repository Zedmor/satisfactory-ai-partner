"""C3 field release, derived from the accepted saved placements."""
from pathlib import Path
from collections import Counter
import json

root=Path(__file__).resolve().parents[1]/'planner/runs/c3'
commission=root/'commission'
def read(k):
    return json.loads((commission/(k+'.json')).read_text())
def xyz(v):
    return [v[a]/100 for a in 'xyz']
def need(test):
    if not test: raise ValueError("C3 receipt mismatch")
report=read('c3-asbuilt')
need(sum(k['count'] for k in report['checks'])==1043)
labels='Cement SteelPlate HighSpeedWire IronPlate Wire Cable SteelPipe QuartzCrystal IronRod IronPlateReinforced Rotor SteelPlateReinforced CircuitBoardHighSpeed'.split()
names=dict(zip(labels,['Concrete','Steel Beam','Quickwire','Iron Plate','Wire','Cable','Steel Pipe','Quartz Crystal','Iron Rod','Reinforced Iron Plate','Rotor','Encased Industrial Beam','AI Limiter']))
def bom(cost):
    return {('Portable Miner' if k=='BP_ItemDescriptorPortableMiner_C' else names[k[5:-2]]):n for k,n in cost.items()}
estimate=commission/'estimate.json'
if not estimate.exists():
    estimate.write_bytes((root/'project.json').read_bytes())
pj=read('estimate')
site,link=pj['packages']
stage,=pj['stages']
installed=root/'installed'
installed.mkdir(exist_ok=True)
structure=dict(members=[],pads=[])
library,groups,files=[],[],[]
paid=Counter()
for key,kind,size in [('frame','Supports',[240,40,48]),('hall','Iron works',[240,40,16]),
    ('east','W1 power mast',[8,8,20]),('west','Miner mast',[8,8,44]),('ore','Ore conveyor',[48,16,40])]:
    m=read(key)
    receipt=read('placed-'+key)
    need(m['cost']==receipt['charged'] and m['name']==receipt['stamp'] and receipt['pose'][:3]==m['origin'])
    for ext in ['.sbp','.sbpcfg']:
        target=root/(m['bp']+ext)
        dest=installed/target.name
        if not dest.is_symlink():dest.symlink_to('../'+m['bp']+ext)
        need(dest.resolve()==target)
    files.append(m['bp']+'.sbp')
    cost=bom(m['cost'])
    paid.update(cost)
    for k in structure:structure[k].extend(m.get(k,[]))
    ident=f'B{len(library)+1:02d}'
    library.append(dict(id=ident,name=m['name'],file=m['name']+'.sbp',kind=kind,sizeM=size,placements=1,uses=[dict(site=site['id'],tiles=[key],placements=1)],bom=cost))
    groups.append(dict(id=ident,name=m['name'],count=1,tiles=[key]))
# The original run lost its moving parts during rework. Only its supports remain.
old=read('feed')
def shift(pt):return [pt[0]+1,pt[1]-1,pt[2]]
for q in old['pads']:structure['pads'].append(dict(q,center=shift(q['center'])))
for q in old['members']:structure['members'].append(dict(q,p=shift(q['p']),q=shift(q['q'])))
pj['library']=dict(blueprints=5,placements=5,dir='installed',list=library,bom=dict(paid),
 note='Five active stamps. The west conveyor reuses 17 installed support elements. Retired feed excluded. Check conveyor roots before placement.')
paid.update(bom(old['cost']))
paid.subtract(bom(read('returned-feed')['refund']))
mine=read('mine')
paid.update(bom(mine['cost']))
w={k:read('wire-'+k) for k in ['east','west','mine','grid']}
cable=sum(q['charged']['Desc_Cable_C'] for q in w.values())
need(paid+Counter(Cable=cable)==bom(report['total']))
east,west=read('east')['at'],read('west')['at']
source=xyz(w['grid']['sockets'][1])
feed=[source,east,xyz(w['east']['sockets'][1])]
branch=[xyz(w['west']['sockets'][1]),west,xyz(w['mine']['sockets'][1])]
link.update(points=feed,ends=[source,feed[-1]],fieldRoute=True,existing=True,what='W1 north to C3 and 518',lengthM=round(sum(r['length']for r in w.values()),2),bom={'Cable':cable},bomSource='Four installed spans',handBuilt='Circuit 3 via W1')
pj['meta']['save'].update(file=report['source'],saved=report['saved'])
pj['meta']['name']='C3 · Eastern iron works · Commissioning'
site.update(tiles=5,glazingDeferred=True,bom=dict(paid),blueprints=groups,bomSource='Paid placements, retained support and miner',
            what='4 Modular Frames/min and 12 Iron Plates/min at design rate',serviceWalk=structure)
site['files']['blueprints']=files
site.pop('fill',None)
ore=read('ore')
site['mine']=dict(name=mine['result']['actor'],xyz=xyz(mine['result']['position_cm']),line=ore['checked']+[ore['end']],socket=ore['start'],end=ore['end'],poles=branch,feeder=east)
site['asBuilt']['note']='Hall at +188 m, yaw 180°. Ore enters through the west gate. C3-Ore proxy at (1304, 3, 152) with verified geometry.'
site['fieldNote']='Commissioning. The process hall and both electrical branches are installed. External access, edge protection and 91 window panels are outstanding.'
for img in ('C3.png','C3.dxf'):
    if (root/'site-cad'/img).is_file():
        site['files']['drawings' if img.endswith('.png') else 'dxf'].insert(0,'site-cad/'+img)
        if img.endswith('.png'):pj['siteDrawings'].insert(0,'site-cad/'+img)
total=bom(report['total'])
pj['bom'].update(total=total,items=len(total),note='Net game charges after the 55 steel beam refund. Excludes glazing, edge guards and permanent access.')
pj['summary'].update(tiles=5,handPlaced=5)
note='Circuit 3 via W1. Allow 87.2 MW process, 5 MW mining and 18 MW lighting. Budget 137.75 MW including margin. Verify live grid reserve.'
power=pj['summary']['power']
power['demandMW'].update({'Miner 518':5,'Lighting allowance':18})
power.update(totalDemandMW=110.2,withSwitchedMW=110.2,requiredMW=137.75,marginPct=63.34,note=note)
pj['summary']['grid']['note']=note
stage.update(bom=total,cumulative=total,stock=dict(covered=True,short={},forCrafts={},eta={},inMachines={},crafts=[],mine=[],note='Installed components paid in game'))
stage['power'].update(demandMW=110.2,note=note,grid=pj['summary']['grid'])
dock=site['docks']['input'][0]
dock.update(stock=0,note='Pure node 518 via 79.94 m Mk.3 belt and lift into ST-101. Physical capacity 120 ore/min from the miner.')
site['facts']['external'][dock['item']].update(note=dock['note'],stock=0)
for t in site['tasks']+stage['tasks']:
    t.pop('check',None)
    t.update(amount=0,text=dock['note'])
(root/'project.json').write_text(json.dumps(pj,indent=1,ensure_ascii=False)+'\n')
(root/'project.md').write_text('# C3 Eastern iron works\n\n'+site['asBuilt']['note']+'\n\n'+site['fieldNote']+'\n\n'+note+'\n\n## Net material cost\n\n'+'\n'.join(f'- {k} × {n}' for k,n in sorted(total.items()))+'\n')
