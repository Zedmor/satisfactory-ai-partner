"""Update the Hamburg live P1 run from the surveyed station. Rerunnable."""
import json
import math
from pathlib import Path
import sys

planner=Path(__file__).resolve().parents[1]/'planner'
sys.path.insert(0,str(planner))
import masterplan

root=planner/'runs/p1'
file=root/'masterplan.json'
layout=root/'production/F-P1/layout.json'
model=json.loads(file.read_text())
floor=json.loads(layout.read_text())
power=model['power']
source=[1312.26,600.63,202.0]
assert power['tieIn'] in ([1036,518,98],source)
assert floor['facility']['origin']['worldX']==1248 and floor['facility']['origin']['worldY']==556
head=next(o for o in floor['facility']['ports'] if o['id']=='P-IN-POWER')
assert [head['x'],head['y']]==[1.5,39]
# South cable outlet, east edge of terminal, north apron, process hall import.
level=floor['meta']['facility']['world']['z']
assert level==132
site=next(s for s in model['sites'] if s['id']=='F-P1')
assert site['z']==level
site['footprint']={'lengthM':184,'widthM':40,'estimated':False,'note':'Issued hall on surveyed frame'}
site['support']={'name':'HUB-P1-Frame','pads':36,'members':96,'bom':{'Concrete':180,'Steel Beam':563}}
def schedule(name):
    return json.loads((root/(name+'.json')).read_text())
wx,lake,main=map(schedule,['wx101','lake','main'])
def metres(xyz):
    return [xyz[k]/100 for k in 'xyz']
at=metres(wx['actor']['xyz'])
intake=metres(wx['pipe']['ports']['FGPipeConnectionFactory'])
assert intake==main['intake'] and main['end']==[1248.5,524,133.75]
runs=main['pipeRuns']
assert all(a[-1]==b[0] for a,b in zip(runs,runs[1:]))
line=[intake,*runs[0],*(p for run in runs[1:] for p in run[1:]),main['end']]
assert math.isclose(sum(main['lifts']),line[-1][2]-intake[2])
# Centreline from the survey, correcting for the six 1.75 m radius elbows.
length=sum(math.dist(a,b) for a,b in zip(line,line[1:]))
length-=sum(len(r)-2 for r in runs)*1.75*(2-math.pi/2)
pole=main['electric'][0]
sourcePole,upper,dock=lake['poles']
wxSocket=metres(wx['electric']['PowerConnection'])
cables=[[sourcePole,upper],[upper,dock],[dock,wxSocket],[dock,pole],
        *[[pole,p] for p in main['electric'][1:]]]
assert max(math.dist(*c) for c in cables)<90
material={}
for stamp in (lake,main):
    for item,n in stamp['cost'].items():
        material[item]=material.get(item,0)+n
service,shop,tee=map(schedule,['service','service-shop','tee'])
# The new T and the recovered corner are a one-for-one exchange.
assert tee['cost']=={'Desc_IronPlate_C':1,'Desc_IronRod_C':2}
for stamp in [service,shop]:
    for item,n in stamp['cost'].items():material[item]=material.get(item,0)+n
# Field spans and pipe joints use the native per-placement rounding.
material['Desc_Cable_C']+=sum(max(1,math.floor(math.dist(*cables[i])/25+.5)) for i in (0,2,3))
material['Desc_CopperSheet_C']+=sum(max(1,math.floor(math.dist(*s)/4+.5)) for s in (line[:2],line[-2:]))
field=dict(line=line,pumps=main['pumps'],poles=[upper,dock,pole],cables=cables,
           stamps=[lake['name'],main['name'],service['name']],cost=material,actor=wx['actor']['name'],
           workshop=metres(shop['actor']['xyz']),landing=tee['origin'])
water=site['water']
water.update(at=at,confirmed=True,mainM=round(length,1),riseM=round(sum(main['lifts']),3),
             pumpsAtM=[round(p[2]-intake[2],3) for p in main['pumps']],field=field)
for route in model['links']:
    if route.get('to')=='F-P1' and route.get('mode')=='belt':
        origin=next(s for s in model['sites'] if s['id']==route['from'])
        route['dzM']=level-origin['z']
# In-world Mk.1 outlet measured 7 m above the base. Drop to the south
# service pad first. A direct diagonal would enter the wall above the slot.
feeder=json.loads((root/'feeder.json').read_text())
points=feeder['poles']
assert points[0]==source and points[-1]==[1249.5,555,level+7]
lengths=[math.dist(a,b) for a,b in zip(points,points[1:])]
assert max(lengths)<90
start,end=points[-2:]
cross=[a+(b-a)*(556-start[1])/(end[1]-start[1]) for a,b in zip(start,end)]
assert 1249<cross[0]<1255 and level+5<cross[2]<level+8
deck=feeder['deck']
assert len(deck)==11
link=next(v for v in model['links'] if v['id']=='PL-F-P1')
poles=len(points)-2
labels=dict(Wire='Wire',IronRod='Iron Rod',IronPlate='Iron Plate',SteelPlate='Steel Beam',Cement='Concrete',Cable='Cable')
parts={labels[k[5:-2]]:v for k,v in feeder['cost'].items()}
parts['Cable']+=sum(math.ceil(x/25) for x in [lengths[0],lengths[-1]])
note='P1 rail station on circuit 3. Installed bypass and access stairs. Four poles and three internal spans in HUB-P1-Feeder. Two field connections at the station and west service opening. Descend from the east platform along the north deck.'
link.update(points=points,fromAt=source,lengthM=round(sum(lengths),1),straightM=round(math.dist(points[0],points[-1]),1),
            spans=len(lengths),poles=poles,deckCenters=deck,bom=parts,note=note,fieldRoute=True,feeder=feeder['name'])
head.update(tieIn=source,note=note)
power.update(tieIn=source,note=note,station='Build_TrainStation_C_2147179690',circuit=3)
bom=model['bom']
bom['byLink'][link['id']]=parts
bx=schedule('bx')
assert bx['name']=='HUB-P1-BX' and bx['end']==[1248.5,522,137]
ore=next(v for v in model['links'] if v['id']=='L-03')
path=[]
for p in bx['line']+[bx['end']]:
    if not path or math.dist(path[-1],p)>.01:
        path.append(p)
rise=round(path[-1][2]-path[0][2],2)
materials={labels[k[5:-2]]:v for k,v in bx['cost'].items()}
ore.update(points=path,fieldRoute=True,conveyor=bx['name'],bom=materials,
           lengthM=round(bx['length'],1),dzM=rise,climbM=rise,
           straightM=round(math.dist(path[0],path[-1]),1),
           note='Installed L-03 on 16 surveyed supports. Mk.3 trunk to the west merger, Mk.2 hall inlet limited to 120/min. Do not place a second copy.')
next(s for s in model['sites'] if s['id']=='BX').update(plan='existing buffer to L-03',
    note='Existing Mk.2 miner on circuit 1. Three Mk.3 sections to the 2,400 ore buffer. L-03 draws from its north outlet.')
bom['byLink'][ore['id']]=materials
# Separate the mine, dry conveyor and electrical costs even though three
# cables and four poles shared the native L-01 stamp.
trunk,shoe=map(schedule,['coal','coal-intake'])
def paid(key):
    return schedule('../l2-live/coal-'+key)
mine=paid('miner')
assert shoe['end']==trunk['start'] and shoe['start']==trunk['source']
assert paid('west')['outlet']['peer']==paid('west')['inlet']['peer']
co=next(s for s in model['sites'] if s['id']=='OP-02-Co')
x,y,z=metres(mine['actor']['xyz'])
co.update(x=x,y=y,z=z,raisedDock=False,installedMiner=dict(yaw=mine['actor']['yaw'],actor=mine['actor']['name'],
    size=[6,14,18],outlet=shoe['start']),note='Installed Mk.2 miner on native node. L-01 intake deck replaces the proposed outpost.')
co['nodes'][0].update(collectM=0)
labels.update(SteelPlateReinforced='Encased Industrial Beam',SteelPipe='Steel Pipe',ModularFrame='Modular Frame')
bom['bySite'][co['id']]={('Portable Miner' if k=='BP_ItemDescriptorPortableMiner_C' else labels[k[5:-2]]):v for k,v in mine['cost'].items()}
path=[]
for pt in [*shoe['line'],shoe['merger'],*trunk['line'],trunk['end']]:
    if not path or math.dist(path[-1],pt)>.01:path.append(pt)
coal=next(l for l in model['links'] if l['id']=='L-01')
grid=next(l for l in model['links'] if l['id']=='PL-OP-02-Co')
ps=trunk['poles']
gridcost={'Wire':12,'Iron Rod':4,'Concrete':4,'Cable':sum(r['cost']['Desc_Cable_C'] for r in [trunk,paid('grid'),paid('load')])}
coalmat={}
for r in [trunk,shoe,paid('west'),paid('grid'),paid('load')]:
    for k,n in r['cost'].items():
        tag=labels[k[5:-2]]
        coalmat[tag]=coalmat.get(tag,0)+n
for k,n in gridcost.items():
    coalmat[k]-=n
    assert coalmat[k]>=0
    if not coalmat[k]:del coalmat[k]
total=shoe['length']+trunk['length']+math.dist(trunk['tip'],trunk['end'])
coal.update(points=path,fieldRoute=True,conveyor=trunk['name'],bom=coalmat,
    lengthM=round(total,1),straightM=round(math.dist(path[0],path[-1]),1),dzM=round(path[-1][2]-z-1,2),
    climbM=round(sum(max(0,b[2]-a[2]) for a,b in zip(path,path[1:])),2),
    note='Installed Mk.3 belt via the east merger. Mk.1 belt and lift inside the hall limit delivery to 60/min. Upgrade these before adding a second feed.')
grid.update(points=ps,fieldRoute=True,bom=gridcost,spans=len(ps)-1,poles=len(ps)-2,
    lengthM=round(sum(math.dist(a,b) for a,b in zip(ps,ps[1:])),1),straightM=round(math.dist(ps[0],ps[-1]),1),
    note='Installed on circuit 3 via the first P1 station pole. Four Mk.1 poles on the conveyor supports. Five connected spans.')
for l in [coal,grid]:bom['byLink'][l['id']]=l['bom']
qm=schedule('quartz-miner')
qx,qy,qz=metres(qm['actor']['xyz'])
qsite=next(s for s in model['sites'] if s['id']=='OP-03-Ra')
qsite.update(x=qx,y=qy,z=qz,raisedDock=False,installedMiner=dict(yaw=qm['actor']['yaw'],actor=qm['actor']['name'],
    size=[6,14,18],outlet=metres(qm['belt']['Output0'])),note='Installed Mk.2 on pure quartz at 100% clock. Rated 240/min. Hall demand 60/min.')
qsite['nodes'][0].update(collectM=0,clock=1,powerMW=15)
bom['bySite'][qsite['id']]={('Portable Miner' if k=='BP_ItemDescriptorPortableMiner_C' else labels[k[5:-2]]):v for k,v in qm['cost'].items()}
qline=next(v for v in model['links'] if v['id']=='L-02')
q=schedule('quartz')
assert q['start']==qsite['installedMiner']['outlet'] and q['end']==[1248.5,518,140]
qpath=[]
for point in q['line']+[q['end']]:
    if not qpath or math.dist(qpath[-1],point)>.01:qpath.append(point)
qp=q['poles']
assert len(qp)==16
qgrid=next(v for v in model['links'] if v['id']=='PL-OP-03-Ra')
qmat={labels[k[5:-2]]:v for k,v in q['cost'].items()}
ncable=sum(schedule('../l2-live/quartz-'+k)['cost']['Desc_Cable_C'] for k in ['grid','load'])
qmat['Cable']+=ncable
qelec={'Wire':42,'Iron Rod':14,'Concrete':14,'Cable':q['cost']['Desc_Cable_C']+ncable}
for k,n in qelec.items():
    qmat[k]-=n
    if not qmat[k]:del qmat[k]
assert qmat=={'Steel Beam':1219,'Concrete':230,'Iron Rod':2,'Iron Plate':2}
qline.update(points=qpath,fieldRoute=True,conveyor=q['name'],bom=qmat,
    lengthM=round(q['length'],1),straightM=round(math.dist(qpath[0],qpath[-1]),1),
    dzM=round(qpath[-1][2]-qpath[0][2],2),climbM=round(sum(max(0,b[2]-a[2]) for a,b in zip(qpath,qpath[1:])),2),
    note='Installed 25 Mk.3 sections into one merger. Mk.1 hall inlet limits the three silica constructors to 60 raw quartz/min total.')
qgrid.update(points=qp,fieldRoute=True,bom=qelec,carriesMW=15,along=qline['id'],spans=len(qp)-1,poles=len(qp)-2,
    lengthM=round(sum(math.dist(a,b) for a,b in zip(qp,qp[1:])),1),straightM=round(math.dist(qp[0],qp[-1]),1),
    note='Circuit 3 from the lake pole to the Mk.2 quartz miner via 14 new poles.')
for l in [qline,qgrid]:bom['byLink'][l['id']]=l['bom']
power['demandMW'][qsite['id']]=15
for p in floor['facility']['ports']:
    if p.get('id')=='P-OUT-POWER-2' and p.get('to')==qsite['id']:p['rate']=15
mw=round(sum(power['demandMW'].values()),1)
power.update(totalDemandMW=mw,withSwitchedMW=round(mw+sum(power['switchedMW'].values()),1),
             requiredMW=round(mw*1.15,1),marginPct=round(100*(power['supplyMW']/mw-1),1),
             overloadMW=max(0,round(mw*1.15-power['supplyMW'],1)))
totals={}
for v in [*bom['byLink'].values(),*bom['bySite'].values()]:
    for item,n in v.items():totals[item]=totals.get(item,0)+n
bom['total']=dict(sorted(totals.items(),key=lambda p:-p[1]))
# Additional steelwork and catwalk stock use standard beam and plate recipes.
basis={'Wire':63,'Iron Rod':94,'Concrete':134,'Cable':61}
costs={'Wire':.5,'Iron Rod':1,'Concrete':3,'Cable':1}
bom['rawEquivalent']=round(12688+sum((totals[k]-n)*costs[k] for k,n in basis.items())
    +8*(parts['Steel Beam']+materials['Steel Beam']-201+coalmat['Steel Beam']-179+qmat['Steel Beam']-487)
    +1.5*(parts['Iron Plate']+materials['Iron Plate']-17+coalmat['Iron Plate']-15+qmat['Iron Plate']-41))
warn="grid: allow 300 MW on circuit 3 via P1 station (1312.26, 600.63, 202). Recheck with both locomotives running. "+note
def update(v):
    if isinstance(v,dict):return {k:update(x) for k,x in v.items()}
    if isinstance(v,list):return [update(x) for x in v]
    if isinstance(v,str):
        if v.startswith('F-P1: the water at ') or v.startswith('F-P1: WX-101'):
            return 'F-P1: WX-101 installed at (1384.78, 452.01, 94.85). Use sheet P1-water for external works in place of the original hall drawings. Check radiation on the west walk. Verify steady flow under load.'
        if v.startswith('site F-P1 stands up to '):return 'site F-P1: floor +132 m on 36 surveyed pads and 96 steel members. Ground at bearings +93.91 to +122.57 m.'
        if v.startswith(('grid: the spare capacity','grid: allow 300 MW')):return warn
        if v.startswith('tie-in ['):return 'tie-in '+str(source)
    return v
model=update(model)
def save(p,data):
    tmp=p.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,indent=1,ensure_ascii=False)+'\n')
    tmp.replace(p)
save(layout,floor)
save(file,model)
gate=root/'gates-G0.json'
save(gate,update(json.loads(gate.read_text())))
summary=root/'base-summary.json'
base=update(json.loads(summary.read_text()))
base['power'].update(power)
base['water']['F-P1'].update({k:water[k] for k in ('riseM','mainM','confirmed','at','pumpsAtM')})
siteplan=root/'siteplan.json'
sp=update(json.loads(siteplan.read_text()))
next(s for s in sp['sites'] if s['id']=='F-P1')['z']=level
next(s for s in sp['sites'] if s['id']==co['id']).update(x0=x-8,x1=x+8,y0=y-3,y1=y+3,z=z,L=16,W=6,cx=x,cy=y)
next(s for s in sp['sites'] if s['id']==qsite['id']).update(x0=qx-3,x1=qx+3,y0=qy-8,y1=qy+8,z=qz,L=6,W=16,cx=qx,cy=qy)
save(siteplan,sp)
save(summary,base)
(root/'masterplan.md').write_text(masterplan.report(model))
print(link['lengthM'],lengths,parts)
