"""Reconcile the R1 planning estimate with native build receipts and the surveyed tie-in."""
from collections import Counter
from pathlib import Path
import json
from math import dist

root=Path(__file__).resolve().parents[1]/'planner/runs/r1'
def read(n):return json.loads((root/(n+'.json')).read_text())
def write(n,a):(root/(n+'.json')).write_text(json.dumps(a,indent=1,ensure_ascii=False)+'\n')
def need(ok):
    if not ok:raise ValueError('R1 native receipt mismatch')
base='production/F-R1/'
stair=read('commission/stair')
hall=read('commission/lit')
frame=read(base+'frame')
saved=read('commission/r1-asbuilt')
need(sum(s['objects'] for s in saved['stamps'])==1054)
pj=read('project')
if pj['summary']['tiles']==24:
    write('commission/estimate',pj)
    (root/'commission/estimate.md').write_bytes((root/'project.md').read_bytes())
pj=read('commission/estimate')
site,link=pj['packages']
stage,=pj['stages']
names='Cement SteelPlate HighSpeedWire IronPlate Wire Cable SteelPipe Silica Plastic ModularFrame QuartzCrystal Motor IronRod IronPlateReinforced'.split()
lookup=dict(zip(['Desc_'+s+'_C' for s in names],['Concrete','Steel Beam','Quickwire','Iron Plate','Wire','Cable','Steel Pipe','Silica','Plastic','Modular Frame','Quartz Crystal','Motor','Iron Rod','Reinforced Iron Plate']))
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
record(hall['name'],'Works',hall['bp'],'Lit production hall',[t['id']for t in read('survey/stamps')['schedule']],[160,48,16],hall['cost'])
record(stair['name'],'Stair',stair['bp'],'West stair bridge',['G3 to R1'],[64,4,31],stair['cost'])
pj['library']=dict(blueprints=10,placements=10,dir='installed',list=library,bom=dict(items),note='One placement per file. The hall combines all 16 floor and roof zones. The separate field line used 4 cable.')
pj['meta']['name']='R1 · Radio control and crystal hall · commissioning'
pj['meta']['save'].update(file=saved['source'],saved=saved['saved'])
site.update(tiles=10,powerMW=131,bom=dict(items),blueprints=groups,bomSource='Verified game inventory debits for 10 assemblies')
site['facts']['powerMW']=131
site['files']['blueprints']=files
site['asBuilt']['note']='Use R1-field for world coordinates. The 16 tile outlines form one assembled hall. Its anchor is one metre south of its drawing origin.'
points=read('survey/approach')
pads=[]
for x in [632,648,676]:
    z=min(p['z']/100 for p in points if p['x']==x)
    pads.append(dict(center=[x,-604,int(z)],ground=round(z,2)))
site['serviceWalk']=dict(pads=pads,members=[dict(p=a,q=b,role='stringer' if a[0]!=b[0] else 'support') for a,b in stair['spans']],path=stair['path'])
ends=[[620,-613.6,123],[689.5,-561,147]]
link.update(fieldRoute=True,points=ends,ends=ends,lengthM=round(dist(*ends),1),what='131 MW including lighting',bom={'Cable':4},bomSource='Field debit of four cable across existing poles',handBuilt='Connected to G3 on circuit 3')
items.update(link['bom'])
pj['bom'].update(total=dict(items),note='Actual installation debit including stairs, lighting and the G3 feeder. Startup stock separate.')
pj['summary'].update(tiles=10,handPlaced=1)
power=pj['summary']['power']
power['demandMW'][site['id']]=131
note='360.9 MW minimum observed spare at G3 before R1. Circuit 3 capacity 2,200 MW. Demand includes 16 lamps.'
power.update(tieIn=ends[0],spareMW=360.9,supplyMW=360.9,totalDemandMW=131,requiredMW=150.7,withSwitchedMW=131,marginPct=175.5,note=note)
pj['summary']['grid']=dict(spareMW=360.9,installedMW=2200,currentMW=1839.1,note=note)
stage.update(bom=dict(items),cumulative=dict(items),stock=dict(covered=True,short={},forCrafts={},eta={},inMachines={},crafts=[],mine=[],note='Already installed'))
stage['power'].update(supplyMW=360.9,demandMW=131,grid=pj['summary']['grid'],note=note)
for t in stage['tasks']+site['tasks']:
    t.pop('check',None)
    t['text']=f"Design buffer for {t['tag']} · {t['amount']} {t['item']}"
write('project',pj)
md=['# R1 radio control hall','',f"Commissioning · {saved['saved']} · {saved['source']} · 1,054 verified components in 10 placements.",'',
    'Use the west stair from G3 (624, −604, 116) to (688, −604, 140). Check for vegetation. The south bearings of S3 are inset by 4 m.',
    'The build anchor is (768, −583, 140). The production drawing origin is (768, −584, 140). All placements face 0°. Use the [field drawing](production/F-R1/cad/R1-field.png) for world coordinates.',
    '',note,'One 90.4 m line connects (620, −613.6, 123) to (689.5, −561, 147). Reserve 151 MW with margin.',
    '', '## Commissioning','',
    'ST-101 to ST-105 require 32 casings, 14 cable, 2 computers, 30 raw quartz and 2.5 reinforced plates per factory minute. Protect 60 quartz/min for P1. The target at ST-106 is 2 radio control units per factory minute. Confirm sustained delivery before release.',
    '','## Installed materials','', '| Material | Paid |','|---|---:|']+[f'| {n} | {v:,} |' for n,v in items.most_common()]
md+=['','## Installed files','']+[f"- [{b['name']}](installed/{b['file']})"for b in library]
(root/'project.md').write_text('\n'.join(md)+'\n')
print(items)
