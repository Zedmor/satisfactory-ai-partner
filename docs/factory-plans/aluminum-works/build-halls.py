"""Generate the Dordrecht Mk.2 building packages. Run with tools/planner/.venv/bin/python and an output directory."""
import csv
import json
import math
import shutil
from collections import defaultdict
from pathlib import Path
import subprocess
import sys
from uuid import NAMESPACE_URL, uuid5

HERE = Path(__file__).resolve().parent
PLANNER = HERE.parents[2] / 'tools/planner'
DATA = HERE.parents[2] / 'references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json'
sys.path.insert(0, str(PLANNER))
import facility as F
from layout import PORTS
from plan import MACHINES

gd = json.loads(DATA.read_text())['gameData']
paths = json.loads((HERE / 'recipe-paths.json').read_text())
recipes = {r['displayName']: r for key, r in gd['recipes'].items() if key in paths}
BIN = 'Storage Container'
GEN = 'Fuel-Powered Generator'
# Slab dimensions, installed game NW corner, height and equipment centres in local east/south metres.
# Each machine sits wholly inside one Mk.2 stamp.
halls = {
    'Receiving': ((40,56),(1064,-384),13,[(BIN,7,19,'Bauxite'),(BIN,15,19,'Coal'),(BIN,23,19,'Raw Quartz'),(BIN,32,19,'Copper Ore'),('Copper Ingot',28,48,1/3)]),
    'Wet': ((64,56),(1176,-384),33,[('Alumina Solution',12,22,2/3),('Alumina Solution',28,22,1/3),('Aluminum Scrap',52,22,.5)]),
    'Dry': ((56,56),(1112,-384),17,[('Silica',8,21,1),('Silica',21,21,1),('Silica',48,21,2/3),('Aluminum Ingot',13,48,1),('Aluminum Ingot',31,48,1)]),
    'Finishing': ((80,56),(1064,-472),17,[('Aluminum Casing',20,23,1),('Alclad Aluminum Sheet',59,23,1)]),
    'Dispatch': ((40,56),(1152,-472),13,[(BIN,12,22,'Aluminum Casing'),(BIN,28,22,'Alclad Aluminum Sheet')]),
    'Power': ((120,80),(530,-24),33,[('Fuel',12,23,1),('Fuel',28,23,1),(GEN,60,24,1),(GEN,100,24,1),(GEN,60,62,1),(GEN,100,62,1)])
}
rates = {'Bauxite':120,'Coal':60,'Raw Quartz':60,'Copper Ore':10,'Aluminum Casing':60,'Alclad Aluminum Sheet':30}

def write(path, obj):
    path.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n')

def make_layout(name):
    (length,width),(ox,oy),height,equipment=halls[name]
    ctx=F.Ctx(gd,F.unlocked(gd,7))
    f=F.new_floor(name,length,width,height,4)
    ports=[]
    def pipe(label,item,rate,points,kind='handoff'):
        f['pipes'].append(dict(id=label,kind=kind,fluid=item,rate=rate,tier='Mk1',points=points))
    for side,extent,fixed in [('S',length,0),('N',length,width),('W',width,0),('E',width,length)]:
        for a in range(0,extent,8):
            for z in range(0,12 if name in ['Power','Wet'] else height-1,4):
                # Service opening on each face, pedestrian gate at the west corner.
                if a==16 and z<8: continue
                kind='door' if side=='W' and a==0 and z==0 else ('window' if z==4 else 'concrete')
                f['walls'].append(dict(side=side,a0=a,a1=a+8,fixed=fixed,z0=z,z1=z+4,kind=kind))
    for idx,(product,x,y,setting) in enumerate(equipment,1):
        tag=f'{name[:2].upper()}-{idx:02}'
        yaw=180 if name=='Wet' and idx==3 else 0
        if product in (GEN,BIN):
            cls='Build_GeneratorFuel_C' if product==GEN else 'Build_StorageContainerMk1_C'
            item='Fuel' if product==GEN else setting
            m=F.mk(tag,cls,x,y,item=item,clock=1,powerMW=-250 if product==GEN else 0)
            if product==GEN:m.update(producedMW=250,fuel='Fuel')
            iorates={'in':[(item,20 if product==GEN else rates[item])], 'out':[] if product==GEN else [(item,rates[item])]}
        else:
            r=recipes[product];cls=r['producedInClasses'][0]
            machine,_,w,l,h,mw,_=MACHINES[cls]
            kw=dict(item=product,recipe=r['className'],recipePath=paths[r['className']],clock=setting,powerMW=mw*setting**1.321928)
            if cls in F.B:m=F.mk(tag,cls,x,y,yaw,**kw)
            else:m=dict(tag=tag,machine=machine,role='process',**{'class':cls},x=x,y=y,z=0,yaw=yaw,w=w,l=l,h=h,**kw,**{'in':[],'out':[]})
            iorates={}
            for io,key in [('in','ingredients'),('out','products')]:
                iorates[io]=[(p['displayName'],p['perMinute']*setting) for p in r[key] if p['unit']=='items']
                if cls not in F.B:
                    for (dx,dy),(item,q) in zip(PORTS[machine][io],iorates[io]):
                        m[io].append(dict(x=x+dx,y=y+dy,face=[x+dx,y+dy],item=item))
        f['machines'].append(m)
        for io in ['in','out']:
            if product==GEN:continue
            for idxport,((item,q),point) in enumerate(zip(iorates[io],m[io])):
                if cls in F.B:
                    xx,yy=point['face'];dy=point['normal'][1];z=point['z']
                else:
                    xx,yy=point['x'],point['y'];dy=-1 if io=='in' else 1;z=5
                    f['lifts'].append(dict(kind='drop' if io=='in' else 'rise',x=xx,y=yy,z0=1,z1=z,dir='down' if io=='in' else 'up',tier=ctx.tier(q),machine=tag,port=idxport,item=item))
                # Short accessible stubs. The extremal dry/receiving row faces the slab edge.
                ey=max(1,min(width-1,yy+dy*4))
                if yy<40<ey:ey=39
                if ey<40<yy:ey=41
                pts=[[xx,yy,z],[xx,ey,z]]
                F.belt(f,f'{tag}-{io}-{idxport}','handoff',item,q,pts[::-1] if io=='in' else pts,ctx)
                ports.append([tag,io,item,round(q,3),'belt '+ctx.tier(q),xx,ey,z])
        if product=='Fuel':
            for io,key in [('in','pipeIn'),('out','pipeOut')]:
                if not m.get(key):continue
                pt=m[key][0];xx,yy=pt['face'];z=pt['z'];ey=yy+4*pt['normal'][1]
                item='Crude Oil' if product=='Fuel' and io=='in' else 'Fuel'
                q=20 if product==GEN else (60 if io=='in' else 40)
                pts=[[xx,yy,z],[xx,ey,z]]
                pipe(tag+'-'+io,item,q,pts[::-1] if io=='in' else pts)
                ports.append([tag,io,item,q,'pipe Mk1',xx,ey,z])
    if name=='Power':
        def fuel_pipe(label,q,xy,kind='header'):
            pipe(label,'Fuel',q,[[x,y,1.75] for x,y in xy],kind)
        fuel_pipe('Fuel-intake',80,[(44,2),(44,7)],'handoff')
        ports.append(['Generator manifold','in','Fuel',80,'pipe Mk1',44,2,1.75])
        fuel_pipe('Fuel-trunk',40,[(44,7),(44,46)])
        for row,yy,gy in [('A',7,24),('B',46,62)]:
            fuel_pipe('Fuel-'+row+'-start',40,[(44,yy),(60,yy)])
            fuel_pipe('Fuel-'+row+'-near',20,[(60,yy),(60,gy-8.6)])
            fuel_pipe('Fuel-'+row+'-far',20,[(60,yy),(100,yy),(100,gy-8.6)])
            f['fluidNodes'].append(dict(id='Fuel-tee-'+row,kind='junction',x=60,y=yy,z=1.75,yaw=0,tier='Mk1',pipes=[]))
        f['fluidNodes'].append(dict(id='Fuel-main-tee',kind='junction',x=44,y=7,z=1.75,yaw=0,tier='Mk1',pipes=[]))
    if name=='Wet':
        def wetline(label,item,q,xy,kind='process'):
            pipe(label,item,q,[[x,y,1.75] for x,y in xy],kind)
        wetline('Fresh-water','Water',120,[(10,38),(10,31)],'handoff')
        ports.append(['WE-01','in','Fresh water',120,'pipe Mk1',10,38,1.75])
        wetline('Return-water','Water',60,[(54,31),(54,36),(26,36),(26,31)])
        wetline('Alumina-A','Alumina Solution',80,[(10,13),(10,6),(26,6)])
        wetline('Alumina-B','Alumina Solution',40,[(26,13),(26,6)])
        wetline('Alumina-feed','Alumina Solution',120,[(26,6),(54,6),(54,13)])
        f['fluidNodes'].append(dict(id='Solution-tee',kind='junction',x=26,y=6,z=1.75,yaw=0,tier='Mk1',pipes=['Alumina-A','Alumina-B','Alumina-feed']))
    powered=[m for m in f['machines'] if m['powerMW']]
    pts=[(m['x']-m['w']/2-2,m['y']) for m in powered]
    if pts:F.poles_chain(f,pts,name[:2]+'P',[[m['tag']] for m in powered])
    f['powerMW']=sum(m['powerMW'] for m in powered)
    site=dict(id=name,x=ox+length/2,y=oy+width/2,z=0)
    facility=dict(ports=[],handPlaced=[],power=dict(producedMW=sum(m.get('producedMW',0) for m in powered),consumedMW=sum(max(0,m['powerMW']) for m in powered)))
    layout=F.finish(site,'works',f'DW-{name} hall',length,width,height,f,facility,ctx,'Mk2',roof=name not in ['Power','Wet'])
    layout['meta']['placement'] = dict(northwestStake=[ox,oy], axes='Tile placement X east, Y south in game. Floor elevation is a field measurement.')
    return layout,ports

def run(*args):
    subprocess.run(args,cwd=PLANNER,check=True,stdout=subprocess.DEVNULL)

def build(name, root):
    model,ports=make_layout(name)
    uid=str(uuid5(NAMESPACE_URL,'satisfactory-partner/dordrecht/aluminum-works/v1/'+name))
    dest=root/uid;rounddir=dest/'round-1';rounddir.mkdir(parents=True)
    lay=rounddir/'layout.json';write(lay,model)
    spec=dict(name=name,designer='Mk2',sizeM=halls[name][0],nwStake=halls[name][1],equipment=halls[name][3])
    write(rounddir/'spec.json',spec)
    with (dest/'ports.csv').open('w') as fp:
        writer=csv.writer(fp);writer.writerow(['Machine','Direction','Stream','Rate/min','Connection','Local east m','Local south m','Above slab m']);writer.writerows(ports)
    py=PLANNER/'.venv/bin/python';cad=rounddir/'cad';tiles=rounddir/'blueprints'
    run('node','tile-bp.mjs',lay,tiles,'--no-assembled','--native-costs')
    run(py,'-I','cad.py',lay,cad)
    gatepath=cad/'gates.json'
    run(py,'-I','verify.py','--facility',DATA,lay,gatepath,'--cad',cad/'cad-summary.json','--bp',tiles/'tile-bp-summary.json')
    run('node','bom.mjs',DATA,tiles,'--out',rounddir/'construction-bom.json','--md',rounddir/'construction-bom.md')
    for path in [cad/'cad-summary.json',tiles/'tile-bp-summary.json',tiles/'manifest.json']:
        obj=json.loads(path.read_text());obj['layout']='../layout.json'
        if 'outDir' in obj:obj['outDir']='.'
        write(path,obj)
    finish_package(name,dest,model)
    print(name,uid, flush=True)


def finish_package(name,dest,model):
    """Check the design flow schedule against each installed machine's catalog recipe."""
    rounddir=dest/'round-1'
    incoming=defaultdict(float)
    outgoing=defaultdict(float)
    with (HERE/'connections.csv').open() as fp:
        for row in csv.DictReader(fp):
            q=float(row['Rate/min'])
            incoming[row['To'],row['Stream']]+=q
            outgoing[row['From'],row['Stream']]+=q
    checks=[]
    for m in model['floors'][0]['machines']:
        tag=m['tag']
        if m['machine']==BIN:
            flows=[(incoming,m['item'],rates[m['item']]),(outgoing,m['item'],rates[m['item']])]
        elif m['machine']==GEN:
            fuel=gd['buildings'][m['class']]['fuels'][0]['fuel']
            flows=[(incoming,'Fuel',fuel['perMinute'])]
        else:
            recipe=gd['recipes'][m['recipe']]
            flows=[(ledger,p['displayName'],p['perMinute']*m['clock'])
                   for ledger,key in [(incoming,'ingredients'),(outgoing,'products')] for p in recipe[key]]
        for ledger,item,rate in flows:
            observed=ledger[tag,item]
            if not math.isclose(observed,rate,abs_tol=.001):raise ValueError((tag,item,observed,rate))
            checks.append(f"{tag} {item} {rate:.3f}/min")
    write(rounddir/'flow-checks.json',checks)
    gp=rounddir/'cad/gates.json'
    report=json.loads(gp.read_text())
    if not all(v['pass'] for v in report.values()):raise ValueError((name,report))
    gates={'G1 material balance':{'pass':True,'warnings':0,'streamsChecked':len(checks)},**{
        k:{'pass':v['pass'],'warnings':sum(not c['pass'] for c in v['checks'])} for k,v in report.items()}}
    manifest=json.loads((rounddir/'blueprints/manifest.json').read_text())
    nw=halls[name][1]
    with (dest/'placement.csv').open('w') as fp:
        w=csv.writer(fp);w.writerow(['Order','Tile','Suggested world X m','Suggested world Y m','Z above surveyed slab m','Size XYZ m'])
        for t in manifest['tiles']:
            x,y,z=t['originBuildingM']
            w.writerow([t['placeOrder'],t['id'],nw[0]+x,nw[1]+y,z,' × '.join(map(str,t['sizeM']))])
    for f in ['connections.csv','commissioning.md']:shutil.copy2(HERE/f,dest/f)
    details=f"{len(manifest['tiles'])} Mk.2 tiles. Field-connect the numbered couplings, external sockets and utility feeder."
    write(dest/'job.json',dict(id=dest.name,title=f"Dordrecht · {name} · Mk.2",source='local',status='ready',detail=details,expansionProject='aluminum-works'))
    (dest/'summary.md').write_text(f"# Dordrecht {name}\n\n{details} See placement.csv for the world-centre staking schedule and ports.csv for the marked machine connections. Use connections.csv and commissioning.md across the six buildings. The floor elevation and field connections require a site survey. The full materials takeoff for this kit is round-1/construction-bom.md. The design passed offline checks. In-game placement and rates await commissioning.\n\nFinal gates: "+json.dumps(gates)+'\n')

if __name__=='__main__':
    root=Path(sys.argv[1]).resolve()
    for name in (sys.argv[2:] or halls):build(name,root)
