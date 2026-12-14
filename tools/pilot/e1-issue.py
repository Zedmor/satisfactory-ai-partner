"""Reconcile the E1 planning estimate with native build receipts and the surveyed tie-in."""
from collections import Counter
from pathlib import Path
import json
from math import dist

root=Path(__file__).resolve().parents[1]/'planner/runs/e1'
def read(n):return json.loads((root/(n+'.json')).read_text())
def write(n,a):(root/(n+'.json')).write_text(json.dumps(a,indent=1,ensure_ascii=False)+'\n')
def need(ok):
    if not ok:raise ValueError('E1 native receipt mismatch')
base='production/F-E1/'

hall=read('commission/fitted')
frame=read(base+'frame')
saved=read('commission/e1-asbuilt')
need(sum(s['objects'] for s in saved['stamps'])==710)
need(saved['north']['input']==5 and saved['north']['sockets']==6)
need(set(saved['freight'])=={'ST-10'+str(n) for n in range(1,8)}|{'AS-101'})
unlocks=read('unlocks')
need(unlocks['session']=='test' and 'Schematic_8-1_C' in unlocks['schematics'] and not unlocks.get('planned'))
need({m['recipe'] for m in saved['machines']}=={m[0] for m in hall['machines']})
initial=Counter()
for row in (root/'commission/mfg-inbound.jsonl').read_text().splitlines()[:4]:
    r=json.loads(row)
    initial[r['item'],r['target'][-4:]]+=r['moved']
need(initial=={('Desc_CircuitBoardHighSpeed_C','7529'):100,('Desc_Stator_C','7527'):60,('Desc_SpaceElevatorPart_2_C','7387'):100})
pj=read('project')
if pj['summary']['tiles']==6 and not (root/'commission/estimate.json').exists():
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
    original=hall['original'] if key=='Works' else name
    need(paid['name']==original and paid['delta']==cost and any(s['name']==original and s['cost']==cost for s in saved['stamps']))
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
for t in frame['tiles']:
    k=t['name']
    record('HUB-'+k,k,base+'structure/'+k,'Support',[k],t['sizeM'],t['cost'])
record(hall['name'],'Works',hall['bp'],'Fitted assembly hall',[t['id']for t in read(base+'bp/manifest')['tiles']],[120,40,18],hall['cost'])
stair=read('commission/stair')
record(stair['name'],'Stair',stair['bp'],'G3 north access',['G3 to E1'],[64,92,44],stair['cost'])
site['serviceWalk']=dict(pads=stair['pads'],members=[dict(p=a,q=b,role='stringer' if a[:2]!=b[:2] else 'support')for a,b in stair['spans']],path=[dict(**m,yaw=m['angle'])for m in stair['path']])
dock=read('commission/dock')
record(dock['name'],'North',dock['bp'],'Elevator receiver',['North'],[8,16,16],dock['cost'])
site['northDock']={k:dock[k] for k in ['name','deck','pads','members','runs','end']}
site['files']['drawings'].insert(0,base+'cad/E1-north.png')
site['files']['dxf'].insert(0,base+'cad/E1-north.dxf')
# Retire only our legacy library links. Preserve historical files and receipts.
for ext in ('.sbp','.sbpcfg'):
    old=folder/('HUB-E1-Startup'+ext)
    if old.is_symlink() and old.readlink()==Path('../'+base+'issue/'+old.name):
        old.unlink()
pj['library']=dict(blueprints=4,placements=4,dir='installed',list=library,bom=dict(items))
pj['library']['note']='The startup shell was fitted in place. HUB-E1-Assembly is the current configuration for new sites. Keep the existing Hamburg hall.'
pj['meta']['name']='E1 · Elevator assembly hall'
pj['checks'].update(tier=unlocks['tier'],basis='Verified against the saved purchases including Nuclear Power')
pj['meta']['save'].update(file=saved['source'],saved=saved['saved'])
site.update(tiles=4,powerMW=27.8,bom=dict(items),blueprints=groups,bomSource='Verified game inventory debits for frame, hall, access bridge and north receiver',what='Assembly Director Systems and Magnetic Field Generators. Design capacity 0.5/min each.')
site['facts']['powerMW']=27.8
feeds={
    'AI Limiter':('ST-101',100,'From HM-1. Allow 40 per 40 generators.'),
    'Adaptive Control Unit':('ST-102',50,'Automatic refill from the control unit manufacturer.'),
    'Stator':('ST-103',60,'Check wire supply before the next batch.'),
    'Supercomputer':('ST-104',25,'Refill waits for HM-1 bay 2B02 to hold 50.'),
    'Versatile Framework':('ST-105',100,'Two 50-item lots from existing assemblers.'),
}
need(set(feeds)==set(site['facts']['external']))
for item,(tag,n,note) in feeds.items():
    feed=site['facts']['external'][item]
    feed.update(stock=n,stockHours=n/(60*feed['rate']),note=f'{tag} received {n} at startup. {note}')
    for dock in site.get('docks',{}).get('input',[]):
        if dock['tag']==tag:
            need(dock['item']==item)
            dock['stock']=n
site['files']['blueprints']=files
site['files']['drawings'].insert(1,base+'cad/E1-access.png')
site['asBuilt']['note']='Field anchor (748, −684, 140). AS-101 rods feed AS-102. ST-106 and ST-107 share the north receiver. Foreman waits for each product to register at elevator input 5.'
ends=[[620,-613.6,123],[689.5,-665,147]]
need(saved['connections']['wires']==11 and saved['connections']['feeder'] and saved['connections']['sockets']==140)
link.update(fieldRoute=True,points=ends,ends=ends,lengthM=round(dist(*ends),1),what='27.8 MW design including lighting',bom={'Cable':4},bomSource='Four cable charged on G3 tie-in',handBuilt='Connected to G3 on circuit 3')
items.update(link['bom'])
pj['bom'].update(total=dict(items),note='Installation debit including the G3 feeder. Feed stock separate.')
pj['summary'].update(tiles=4,handPlaced=1)
power=pj['summary']['power']
note='Circuit 3 via G3 southwest feeder. 27.8 MW for all machines and six lights. Reserve 32 MW including margin.'
power.update(tieIn=ends[0],note=note)
pj['summary']['grid']['note']=note
stage.update(bom=dict(items),cumulative=dict(items),stock=dict(covered=True,short={},forCrafts={},eta={},inMachines={},crafts=[],mine=[],note='Installed and paid'))
stage['power'].update(demandMW=27.8,grid=pj['summary']['grid'],note=note)
for t in stage['tasks']+site['tasks']:
    t.pop('check',None)
    n={'ST-101':100,'ST-102':50,'ST-103':60,'ST-104':25,'ST-105':100}.get(t['tag'],0)
    if n:
        t.update(amount=n,note='Startup batch',text=f"Loaded {n} {t['item']} into {t['tag']}.")
    if t['tag'] in ('ST-106','ST-107'):
        t.update(note='Automatic freight',text='Shared north receiver to elevator input 5. Confirm the previous shipment first.')
write('project',pj)
md=['# E1 elevator assembly hall','',f"Installed in four placements. {saved['saved']} · {saved['source']} · 710 verified elements.",
    '','[Field drawing](production/F-E1/cad/E1-survey.png) · [Exterior](commission/exterior.png) · [Settings](commission/as103.png)',
    '',note,'','[G3 north bridge](production/F-E1/cad/E1-access.png) starts at (624, −616, 116). Climb east, turn north and follow the bridge to E1’s west door (688, −700, 140).','', '## First batch','',
    'ST-102 received 50 Adaptive Control Units. ST-104 received 25 Supercomputers. AS-103 feeds ST-106 at 0.5/min design. Allow 50 factory minutes plus belt travel. Foreman transfers finished systems into the north buffer. The lift feeds Input 5 and the next transfer waits for the elevator ledger.',
    'Foreman refills ST-102 and ST-104 directly from the two manufacturers through the pilot mod. HM-1 keeps a reserve of 50 Supercomputers. In the HM-1 lobby, the E1 page shows storage and assembler inputs. Parts on belts are excluded.',
    '', '## Conveyor survey at save time', '',
    *[f"- {k} · {v['metres']:.2f} m · {v['inTransit']} in transit" for k,v in saved['freight'].items()], '',
    'The original stamp had a stale recipe path. The operator selected the unlocked recipe on AS-103. The corrected issue matches that configuration.',
    'AS-101 at 12.5% makes rods for AS-102 at 50%. ST-101 received 100 AI limiters, ST-103 received 60 stators and ST-105 received 100 versatile frameworks. This covers 40 generators via ST-107. The extra 60 limiters remain for the next batch.',
    'The historical HUB-E1-Startup placement was fitted in place. HUB-E1-Assembly includes all three recipes for future sites. Do not place it over Hamburg.',
    'Clear trees from the roof and aisle, inspect the G3 north bridge and monitor the north dispatch. Keep the south strip clear for expansion.',
    '', '[North receiver and lift](production/F-E1/cad/E1-north.png) · [CAD](production/F-E1/cad/E1-north.dxf)', '', '## Materials consumed','']+[f'- {n} {label}' for label,n in sorted(items.items())]
(root/'project.md').write_text('\n'.join(md)+'\n')
