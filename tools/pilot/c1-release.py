"""Reconcile the C1 planning estimate with native build receipts and the surveyed tie-in."""
from collections import Counter
from pathlib import Path
import json
from math import dist

root=Path(__file__).resolve().parents[1]/'planner/runs/c1'
def read(n):return json.loads((root/(n+'.json')).read_text())
def write(n,a):(root/(n+'.json')).write_text(json.dumps(a,indent=1,ensure_ascii=False)+'\n')
def need(ok):
    if not ok:raise ValueError('C1 native receipt mismatch')
base='production/F-C1/'

hall=read('commission/core')
frame=read(base+'frame')
saved=read('commission/c1-asbuilt')
need(sum(s['objects'] for s in saved['stamps'])==345)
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
for t in frame['tiles']:
    k=t['name']
    record('HUB-'+k,k,base+'structure/'+k,'Support',[k],t['sizeM'],t['cost'])
feed=read('commission/feed')
record(hall['name'],'Core',hall['bp'],'Production',['Core'],[40,104,14],hall['cost'])
record(feed['name'],'Feed',feed['bp'],'Intake and poles',['Feed'],[78,108,44],feed['cost'])
stair=read('commission/stair')
record(stair['name'],'Stair',stair['bp'],'E1 footbridge',['Bridge'],[16,32,24],stair['cost'])
need(saved['connections']==dict(sockets=132,wires=6,routes=13) and len(saved['feeders'])==6)
pj['library']=dict(blueprints=4,placements=4,dir='installed',list=library,bom=dict(items),note='Four paid stamps. Enclosure and lighting deferred.')
pj['meta']['name']='C1 · Construction materials · Open production floor'
pj['meta']['save'].update(file=saved['source'],saved=saved['saved'])
site.update(tiles=4,bom=dict(items),blueprints=groups,bomSource='Installed frame, core, access bridge and intake. Deferred enclosure excluded.',what='Installed nominal 40 concrete and 3 reinforced plates/min. Open floor.',openCore=True)
site['files']['blueprints']=files
site['files']['drawings'].insert(0,'site-cad/C1.png')
site['files']['dxf'].insert(0,'site-cad/C1.dxf')
site['support']=dict(installed=True,name=frame['name'],pads=len(frame['pads']),members=len(frame['members']),placements=1,bom={lookup[k]:n for k,n in frame['cost'].items()})
site['asBuilt']['note']='C1 frame and core at (844, −700), floor +144, yaw -90. Original envelope drawings show future shell.'
site['serviceWalk']={k:feed[k] for k in ['pads','members']}
shaft=read('commission/miner')
site['serviceWalk']['pads'].extend(stair['pads'])
site['serviceWalk']['members'].extend(dict(p=a,q=b,role='support')for a,b in stair['spans'])
site['serviceWalk']['path']=[dict(**v,yaw=v['angle'])for v in stair['path']]
miner=shaft['actor']
site['mine']={'name':miner['name'],'xyz':[miner['xyz'][k]/100 for k in 'xyz'],'line':feed['checked'],'socket':feed['start'],'end':feed['end']}
ends=feed['poles']
wire=sum(read('commission/wire-'+str(i))['cable'] for i in [0,1])
need(wire==3)
link.update(fieldRoute=True,points=ends,ends=[ends[0],ends[-1]],lengthM=round(sum(dist(a,b)for a,b in zip(ends,ends[1:])),1),what='Circuit 3 north supply. Miner on its own branch.',bom={'Cable':wire+3},bomSource='Both field ties and the miner drop',handBuilt='Connected to circuit 3')
items.update(link['bom'])
mining=dict(zip(['Portable Miner','Modular Frame','Encased Industrial Beam','Steel Pipe'],[shaft['delta'][k] for k in ['BP_ItemDescriptorPortableMiner_C','Desc_ModularFrame_C','Desc_SteelPlateReinforced_C','Desc_SteelPipe_C']]))
items.update(mining)
for k,v in mining.items():site['bom'][k]=site['bom'].get(k,0)+v
pj['bom'].update(total=dict(items),items=len(items),note='Paid stamps, miner and cable ties. Deferred shell excluded.')
pj['summary'].update(tiles=4,handPlaced=4)
note='Circuit 3 via north pole. Hall 17.9 MW and miner 12 MW. Allow 34.4 MW including margin. Enclosure and lighting deferred.'
power=pj['summary']['power']
power['demandMW']['miner']=12
power.update(tieIn=ends[0],note=note,requiredMW=34.4,totalDemandMW=29.9,withSwitchedMW=29.9,marginPct=84)
pj['summary']['grid']['note']=note
stage.update(bom=dict(items),cumulative=dict(items),stock=dict(covered=True,short={},forCrafts={},eta={},inMachines={},crafts=[],mine=[],note='Installed and paid'))
stage['power'].update(demandMW=29.9,grid=pj['summary']['grid'],note=note)
for t in stage['tasks']+site['tasks']:
    t.pop('check',None)
    n={'ST-101':120,'ST-103':300}.get(t['tag'],0)
    t.update(amount=n,note='Protected automatic transfer',text=f"Initial charge {n} {t['item']} at {t['tag']}")
write('project',pj)
shell=read('commission/shell')
md=['# C1 construction materials','',f"Verified {saved['saved']} · {saved['source']} · 345 components plus the miner and three field wires.",
    '','[Field drawing](site-cad/C1.png) · [DXF](site-cad/C1.dxf) · [Installed core](commission/c1-overview.png)','',note,
    '', 'Walk out the E1 east door at X 808, Y −700, elevation 140. Turn south, climb four metres and turn east to the C1 deck at X 824, Y −676.', '', '## Stock routes','', 'ST-101 receives iron plates, ST-102 receives limestone from 439_1 and ST-103 receives screws. Output ST-104 serves 1A02 (concrete), ST-105 serves 2A01 (reinforced plate).',
    '','## Deferred shell','', 'Clear the tree on the west receiving side before fitting the enclosure. The complete layout includes these future works. Do not place the assembled building on the installed floor.','']
for k,v in shell['cost'].items():md.append(f'- {lookup[k]} × {v}')
(root/'project.md').write_text('\n'.join(md)+'\n')
