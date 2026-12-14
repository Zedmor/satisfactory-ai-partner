"""Reconcile the C2 planning estimate with native build receipts and the surveyed tie-in."""
from collections import Counter
from pathlib import Path
import json
from math import dist

root=Path(__file__).resolve().parents[1]/'planner/runs/c2'
def read(n):return json.loads((root/(n+'.json')).read_text())
def write(n,a):(root/(n+'.json')).write_text(json.dumps(a,indent=1,ensure_ascii=False)+'\n')
def need(ok):
    if not ok:raise ValueError('C2 native receipt mismatch')
base='production/F-C2/'

hall=read('commission/core')
frame=read('commission/frame')
saved=read('commission/c2-asbuilt')
need(sum(s['objects'] for s in saved['stamps'])==217)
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
stair=read('commission/stair')
for key,m,kind,size in [('Frame',frame,'Steel portals',[38,104,15]),('Core',hall,'Cable production',[24,104,10]),('Stair',stair,'West stair',[16,24,16])]:
    record(m['name'],key,m['bp'],kind,[key],size,m['cost'])
need(saved['connections']==dict(sockets=134,wires=9,routes=19) and saved['grid'])
feed=read('commission/feeder')
need(feed['links']==[2,4] and feed['cable']==1)
ends=[[863,-649.5,151],[855,-663.5,167]]
pj['library']=dict(blueprints=3,placements=3,dir='installed',list=library,bom=dict(items),note='Each stamp placed once. One additional cable for the C1 connection.')
pj['meta']['name']='C2 · Cable production above C1'
pj['meta']['save'].update(file=saved['source'],saved=saved['saved'])
site.update(tiles=3,bom=dict(items),blueprints=groups,bomSource='Three in-game construction receipts',what='60 cable/min design. Four wire constructors feed two cable constructors. Enclosure deferred.',openCore=True)
site['files']['blueprints']=files
site['files']['drawings'].insert(0,'site-cad/C2.png')
site['files']['dxf'].insert(0,'site-cad/C2.dxf')
site['asBuilt']['note']='Installed upper floor at (844, −700, 160), yaw −90. Enter from the west at (824, −660, 144). The architectural study includes a future shell.'
site['serviceWalk']=dict(pads=[],members=frame['members']+stair['members'],path=[dict(**v,yaw=v['angle'])for v in stair['path']])
link.update(fieldRoute=True,points=ends,ends=ends,lengthM=round(dist(*ends),2),what='C1 south pole to C2',bom={'Cable':1},bomSource='Power line construction receipt',handBuilt='Circuit 3')
items.update(link['bom'])
note='C1 south pole to the east edge, circuit 3. Reserve 30 MW for a 24 MW load.'
pj['bom'].update(total=dict(items),items=len(items),note='Native costs including field feeder. Future enclosure excluded.')
pj['summary'].update(tiles=3,handPlaced=1)
pj['summary']['power'].update(tieIn=ends[0],note=note)
pj['summary']['grid']['note']=note
stage.update(bom=dict(items),cumulative=dict(items),stock=dict(covered=True,short={},forCrafts={},eta={},inMachines={},crafts=[],mine=[],note='Installed and paid'))
stage['power'].update(demandMW=24,grid=pj['summary']['grid'],note=note)
for t in stage['tasks']+site['tasks']:
    t.pop('check',None)
    t.update(amount=79,note='Startup',text='Loaded 79 copper ingots. Monitor automatic receipts at C2 ST-101.')
write('project',pj)
text=['# C2 · Cable production above C1','',f"Verified 217 elements in {saved['source']} · {saved['saved']}",'',
      '[Installed plan](site-cad/C2.png) · [DXF](site-cad/C2.dxf) · [West access](commission/c2-stair.png) · [In-game view](commission/c2-overview.png)','',
      'From C1 at (824, −660, 144), climb north and turn right onto the west landing at +160 m. Walk the stair before routing traffic. Keep the deck edges clear pending guards and enclosure.',
      '',note,'','## Material route','',
      'Copper ingots enter ST-101. Four wire constructors supply two cable constructors. ST-102 is the outbound bin for HM-1 bay 1B01. The pilot moves stock between sites. Local belts and lifts are physical.',
      'Design capacity is 60 cable per factory minute, subject to spare copper and the startup fill of the conveyor network. Verify the first HM-1 receipt and a sustained run before counting it for Phase 4.',
      '','## Paid materials','']+[f'- {n} {k}' for k,n in sorted(items.items())]
(root/'project.md').write_text('\n'.join(text)+'\n')
print(items)
