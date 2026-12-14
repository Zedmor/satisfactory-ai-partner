"""Build a reusable Stage A shed kit. Use the repo's tools/planner/.venv/bin/python -IB."""
import csv
import importlib.util
import json
import math
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

repo = Path(sys.argv[1]).resolve()
output = Path(sys.argv[2]).resolve()
output.mkdir(parents=True, exist_ok=True)
src = repo / 'docs/factory-plans/aluminum-works'
spec = importlib.util.spec_from_file_location('halls', src / 'build-halls.py')
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)
F = h.F
zones = {'Logistics': 0, 'Dry': 48, 'Wet': 104}
origins = {'A': (696, -624, 140), 'B': (696, -712, 140)}
# Original process settings, machine classes and port geometries are reused.
positions = [(5,10),(13,10),(21,10),(29,10),(9,29),(23,28),(32,48),(6,49),(15,49)]
machines = h.halls['Receiving'][3]+h.halls['Finishing'][3]+h.halls['Dispatch'][3]
tags = ['RE-01','RE-02','RE-03','RE-04','RE-05','FI-01','FI-02','DI-01','DI-02']
h.halls['Logistics'] = ((48,56),(696,-624),17,[(r,x,y,s) for (r,_,_,s),(x,y) in zip(machines,positions)])
def rename(obj,names):
    if isinstance(obj,list):return [rename(v,names) for v in obj]
    if isinstance(obj,dict):return {k:rename(v,names) for k,v in obj.items()}
    if isinstance(obj,str):
        for old,new in names.items():
            if obj.startswith(old):return new+obj[len(old):]
    return obj

def align(layout,x,y,z):
    b=layout['building']
    origin={'worldX':x,'worldY':y,'note':'NW corner in game metres. Add local east, south and up to the stake.'}
    center=dict(x=x+b['length']/2,y=y+b['width']/2,z=z,yaw=0)
    layout['facility']['origin']=origin
    layout['meta']['facility'].update(origin=origin,world=center)
    layout['meta']['placement']=dict(northwestStake=[x,y,z],axes='Tile center offsets in game +X east, +Y south, +Z up. Yaw 0.')
    layout['meta']['conventions'].update(origin='slab NW corner',axes='Game X east, Y south, Z up')
    return center
def align_manifest(m,center,nw):
    m['facility']['world']=center
    m['frames']={'building':'Zone NW at '+str(nw)+', game metres east/south/up. Add originBuildingM to this stake.','blueprint':'Centimetres relative to tile center; +X east, +Y south, +Z up at yaw zero.'}
    m['howToPlace'][1:4]=['Place floor stamps in placeOrder before roof stamps. Use the current world-center schedules at yaw 0.','The local drawing origin is the game NW slab corner. For the future shed B subtract 88 m from Line A world Y.' if center['z']==140 else 'Use power-tile-stakes.csv for the six current Hamburg tile centers.']
    return m

def layout(zone):
    source,ports=h.make_layout(zone)
    f=source['floors'][0]
    if zone=='Logistics':
        lut={m['tag']:t for m,t in zip(f['machines'],tags)}
        f=rename(f,lut)
        ports=rename(ports,lut)
        # Use direct low-level belts on the actual assembler sockets. Default lift
        # axes would sit across the y=40 seam or against the outer wall at y=56.
        fi=next(m for m in f['machines'] if m['tag']=='FI-02')
        f['lifts']=[v for v in f['lifts'] if v['machine']!='FI-02']
        for io,face,end in [('in',42,40.5),('out',53,55.5)]:
            for i,q in enumerate(fi[io]):
                x=q['x'];q.update(y=face,face=[x,face])
                b=next(b for b in f['belts'] if b['id']==f'FI-02-{io}-{i}')
                pts=[[x,face,1],[x,end,1]]
                b['points']=pts[::-1] if io=='in' else pts
                port=next(pt for pt in ports if pt[:3]==['FI-02',io,q['item']])
                port[6:]=[end,1]
        # Open Receiving and Dispatch along their exterior socket approaches.
        f['walls']=[wall for wall in f['walls'] if not (
            wall['z0']<8 and (wall['side']=='S' and wall['a0']<32 or
                              wall['side']=='N' and wall['a0'] in [0,8,24,32]))]
    if zone=='Wet':
        # Fresh water enters via the south facade to WE-01 at local (10,38).
        f['walls']=[w for w in f['walls'] if not (w['side']=='N' and w['a0']==8 and w['z0']<8)]
    # East and west of the two shared ends must remain completely open.
    f['walls']=[w for w in f['walls'] if not (w['side']=='E' and zone!='Wet' or w['side']=='W' and zone!='Logistics')]
    w,d=h.halls[zone][0]
    ox,oy,z=origins['A']
    site=dict(id=zone,x=ox+zones[zone]+w/2,y=oy+d/2,z=z)
    fac=dict(source['facility']);fac.pop('origin',None)
    model=F.finish(site,'works','AL-'+zone+' process shed',w,d,f['height'],f,fac,F.Ctx(h.gd,F.unlocked(h.gd,7)),'Mk2',roof=zone!='Wet')
    align(model,ox+zones[zone],oy,z)
    return model,ports

def table(path, header, records):
    with path.open('w', newline='', encoding='utf-8') as fh:
        writer=csv.writer(fh)
        writer.writerow(header)
        writer.writerows(records)

def read(path):
    return json.loads(path.read_text())

def require(value, message):
    if not value:
        raise ValueError(message)

def build(root):
    tiles=root/'blueprints'
    tiles.mkdir()
    stamps=[];sockets=[];gates={};checks=[];socket_keys=set()
    with (src/'connections.csv').open(newline='') as fh:
        flow=[r for r in csv.DictReader(fh) if any(r[k][:3] in {'RE-','FI-','DI-','DR-','WE-'} for k in ['From','To'])]
    for r in flow:
        r['Connection']=r['Connection'].replace('across street','across open bay').replace('inside receiving','inside Logistics')
    table(root/'connections.csv',list(flow[0]),[r.values() for r in flow])
    inrates=Counter();outrates=Counter()
    for r in flow:
        inrates[r['To'],r['Stream']]+=float(r['Rate/min'])
        outrates[r['From'],r['Stream']]+=float(r['Rate/min'])
    for zone,offset in zones.items():
        dest=root/'zones'/zone
        dest.mkdir(parents=True)
        model,ports=layout(zone)
        lay=dest/'layout.json'
        h.write(lay,model)
        with TemporaryDirectory() as temp:
            work=Path(temp)
            bp=work/'blueprints'
            cad=work/'cad'
            h.run('node','tile-bp.mjs',lay,bp,'--no-assembled','--native-costs')
            py=h.PLANNER/'.venv/bin/python'
            h.run(py,'-IB','cad.py',lay,cad)
            h.run(py,'-IB','verify.py','--facility',h.DATA,lay,dest/'gates.json','--cad',cad/'cad-summary.json','--bp',bp/'tile-bp-summary.json')
            zone_gates=read(dest/'gates.json')
            require(all(v['pass'] for v in zone_gates.values()),str(zone_gates))
            gates[zone]=zone_gates
            summary=read(bp/'tile-bp-summary.json')
            require(summary['verify']['ok'] and not summary['blocking']['count'], f'{zone} blueprint verification failed')
            require(all(v['code']=='port-foundry-out' for v in summary['layoutProblems']),str(summary['layoutProblems']))
            summary.update(layout='layout.json',outDir='../../blueprints')
            h.write(dest/'tile-bp-summary.json',summary)
            manifest=read(bp/'manifest.json')
            nw=model['meta']['placement']['northwestStake']
            align_manifest(manifest,model['meta']['facility']['world'],nw)
            manifest['layout']='layout.json'
            h.write(dest/'manifest.json',manifest)
            available=[]
            for t in manifest['tiles']:
                require(max(t['designerFoundations'].values() if isinstance(t['designerFoundations'],dict) else t['designerFoundations'])<=5, f'{zone}: oversized tile')
                for fname in t['files'].values():
                    require(not (tiles/fname).exists(),fname)
                    shutil.copyfile(bp/fname, tiles/fname)
                x,y,z=t['originBuildingM']
                stamps.append((t['floor']=='roof' or t['id'].startswith('RF'),zone,t['blueprintName'],offset+x,y,z,*t['sizeM']))
                for end in t['externalEnds']:
                    loc=tuple(round(a+b,3) for a,b in zip((x,y,z),end['atTileM']))
                    available.append((loc,t['blueprintName'],end.get('belt',end.get('pipe'))))
            for tag,io,item,q,kind,x,y,z in ports:
                matches=[(stamp,key) for coord,stamp,key in available if coord==(x,y,z) and (key.startswith(tag+'-'+io+'-') or key=='Fresh-water' and item=='Fresh water')]
                require(len(matches)==1,f'Missing or ambiguous modeled socket {tag} {io} {item} at {(x,y,z)}')
                stamp,key=matches[0]
                require(key not in socket_keys,key);socket_keys.add(key)
                sockets.append((zone,tag,io,item,q,kind,key,stamp,offset+x,y,z))
            require(len(available)==len(ports),f'{zone} has unlisted handoffs')
        # Confirm each whole machine clearance rectangle fits its one zone-local tile.
        for t in model['tiles']:
            for m in t.get('machines',[]):
                require(t['x0']<=m['x']-m['w']/2 and m['x']+m['w']/2<=t['x1'] and
                        t['y0']<=m['y']-m['l']/2 and m['y']+m['l']/2<=t['y1'] and
                        m['h']<=t['z1'],f"{m['tag']} crosses {t['id']}")
                if m['machine']==h.BIN:
                    expected=[(ledger,m['item'],h.rates[m['item']]) for ledger in (inrates,outrates)]
                else:
                    recipe=h.gd['recipes'][m['recipe']]
                    expected=[(ledger,v['displayName'],v['perMinute']*m['clock']) for ledger,field in [(inrates,'ingredients'),(outrates,'products')] for v in recipe[field]]
                for ledger,item,rate in expected:
                    got=ledger[m['tag'],item];require(math.isclose(got,rate,abs_tol=.001),f"{m['tag']} {item}: {got} vs {rate}")
                    checks.append([m['tag'],'in' if ledger is inrates else 'out',item,rate,got])
    require(len(stamps)==20 and len(sockets)==38 and len({r[0] for r in checks})==17,'Incomplete kit')
    placement=[];ports_world=[]
    for line,(ox,oy,oz) in origins.items():
        for i,(_,zone,stamp,x,y,z,w,d,height) in enumerate(sorted(stamps,key=lambda r:r[0]),1):
            placement.append([line,i,zone,stamp,x,y,z,ox+x,oy+y,oz+z,0,w,d,height])
        for zone,tag,io,item,q,kind,key,stamp,x,y,z in sockets:
            ports_world.append([line,zone,tag,io,item,q,kind,key,stamp,x,y,z,ox+x,oy+y,oz+z])
    table(root/'placement.csv',['Line','Order','Zone','Blueprint','Shed east m','Shed south m','Above slab m','World X m','World Y m','World Z m','Yaw deg','Tile east m','Tile south m','Tile height m'],placement)
    table(root/'ports.csv',['Line','Zone','Tag','Direction','Stream','Rate/min','Connection','Socket','Blueprint','Shed east m','Shed south m','Above slab m','World X m','World Y m','World Z m'],ports_world)
    table(root/'flow-checks.csv',['Tag','Direction','Stream','Recipe or bin rate/min','Scheduled rate/min'],checks)
    h.run('node','bom.mjs',h.DATA,tiles,'--out',root/'construction-bom.json','--md',root/'construction-bom.md')
    bom=read(root/'construction-bom.json')
    require(not bom['unpriced'],str(bom['unpriced']))
    table(root/'construction-bom.csv',['Material','Line A estimated','Optional identical Line B estimated'],[[k,n,n] for k,n in bom['total'].items()])
    h.write(root/'gates.json',dict(offline=True,materialBalancePass=True,rateChecks=len(checks),machineEnvelopesChecked=17,taggedSocketsChecked=38,zoneGates=gates))
    shutil.copyfile(Path(__file__),root/'build-shed.py')
    (root/'README.md').write_text("""# Aluminum process shed · Mk.2

Place the 20 matched blueprint pairs in blueprint mode at zero yaw, using the world tile centers in placement.csv. Stage A starts at (696, −624), slab top Z140 m. The B rows reserve the same shed at (696, −712), also at Z140 m. Install one line now. The original power kit is separate.

Game +X is east and +Y south. Both dimensions of the slab, 168 × 56 m, include the three adjoining bays. The west bay occupies x0–48, Dry x48–104 and Wet x104–168. The bays share open ends. The logistics and dry roof stamps have top Z157, underside Z156. Wet has an open roof for the refinery towers.

Copy the contents of blueprints/ into the appropriate game's blueprint session folder. Each tile carries its own native construction cost. Check it in the Mk.2 build preview after loading the session. Commission one line before duplicating it. The BOM estimates construction of the supplied stamps for one line. Allow separately for all site supports, field belts, splitters, mergers, utility runs and tile stitches.

Place the twelve floor stamps first, then the eight roof stamps. Use the socket names, item rates, enclosing tile and world coordinates in ports.csv. Connect splitters, mergers and belt handoffs according to connections.csv; the schedule includes the field-built material routes. Connect the three zone power chains to the works feeder. Each zone manifest lists the short pipe and power stitches between its tiles. The wet kit contains the fresh handoff, isolated return and alumina-solution tee. Keep the water circuits separate. Bring fresh water from the exterior opening at shed east 112–120 m on the south facade; final handoff is (114,38,1.75) relative to the shed. Inbound ore and outbound products have separate openings in Logistics.

The generator verifies binary round trips, Mk.2 bounds, machine integrity, tagged ends, site placement, drawings and scheduled rates. Gate warnings cover estimated machine dimensions, foundry output calibration and inferred recipe paths. Confirm hologram fit, recipe names and clocks, belt flow, wet pipe stitches, and throughputs of 60 casings/min and 30 sheets/min in game. All blueprint generation and verification here were offline.

Rebuild with the local planner virtual environment and its existing template downloads:

```sh
tools/planner/.venv/bin/python -IB /path/to/build-shed.py "$PWD" /tmp/shed-rebuild
```
""")
    print(f'{len(stamps)} tiles, {len(checks)} rate checks, {len(sockets)} verified sockets',flush=True)

if __name__=='__main__':
    with TemporaryDirectory(dir=output) as temp:
        root=Path(temp)/'process-shed';root.mkdir()
        build(root)
        archive=Path(temp)/'process-shed-Mk2.zip'
        with ZipFile(archive,'w',ZIP_DEFLATED) as z:
            for p in sorted(root.rglob('*')):
                if p.is_file():z.write(p,p.relative_to(root))
        with ZipFile(archive) as z:require(z.testzip() is None,'CRC failed')
        # Publish only after all three zones and the ZIP validate.
        archive.replace(output/archive.name)
        for name in ('ports.csv','placement.csv','construction-bom.csv','gates.json'):
            shutil.copyfile(root/name,output/name)
