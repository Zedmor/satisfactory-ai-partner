"""L-01 mine to P1. Metre-scale 3D DXF with the field intake and power route."""
import json
import math
from pathlib import Path

import ezdxf
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt

root=Path(__file__).resolve().parents[1]/'planner/runs/p1'
out=root/'site-cad'
def get(stem):
    return json.loads((root/(stem+'.json')).read_text())
master=get('masterplan')
b,shoe=get('coal'),get('coal-intake')
built=get('../l2-live/p1-installed')
for t in [b,shoe]:
    stamp=next(s for s in built['stamps'] if s['name']==t['name'])
    assert stamp['cost']==t['cost'] and stamp['objects']==t['entities']
link=next(v for v in master['links'] if v['id']=='L-01')
grid=next(v for v in master['links'] if v['id']=='PL-OP-02-Co')
pts=link['points']
poles=b['poles']
assert poles==grid['points'] and len(built['coal']['supply'])==len(poles)
assert built['coal']['path'][-1]=='Build_OilRefinery_C_2147319992'
assert abs(link['lengthM']-built['coal']['metres'])<.1
doc=ezdxf.new('R2018',setup=True)
doc.units=6
space=doc.modelspace()
for layer,color in [('MK3',30),('PIER',8),('STEEL',9),('NOTE',7),('MERGER',5),('CIRCUIT3',4),('CROSSING',3)]:
    doc.layers.add(layer,color=color)
def world(p):return p[0],-p[1],p[2]
def route(line,layer):space.add_polyline3d([world(p) for p in line],dxfattribs={'layer':layer})
def note(p,txt):space.add_text(txt,height=.8,dxfattribs={'layer':'NOTE'}).set_placement(world(p))
def box(p,r,h,layer):
    x,y,z=p
    v=[(x+r*i,y+r*j,z) for i,j in [(-1,-1),(-1,1),(1,1),(1,-1)]]
    w=[(x,y,z+h) for x,y,z in v]
    route(v+v[:1],layer)
    route(w+w[:1],layer)
    for a,c in zip(v,w):route([a,c],layer)
route(pts,'MK3')
route(poles,'CIRCUIT3')
for x,y,z in poles[1:-1]:route([[x,y,z-7],[x,y,z]],'CIRCUIT3')
for m in b['members']:route([m['p'],m['q']],'STEEL')
x,y,z=shoe['merger']
box((x,y,z-1),1,2,'MERGER')
note(pts[0],'MN-101 / coal')
note(pts[-1],'P1 / 60 per min')
bx=[(1204,562,137),(1228,562,137),(1228,540,137)]
route(bx,'CROSSING')
note([1225,562,141.5],'L-01 above L-03 / centreline separation 4.5 m')
navy,blue,slate,pale,warm,wet='#153248','#126581','#527287','#e3ebf0','#bc500c','#007f74'
plt.rcParams.update({'text.color':navy,'axes.labelcolor':slate,'xtick.color':slate,'ytick.color':slate})
fig=plt.figure(figsize=(16,10),facecolor='#f7fafb')
plan=fig.add_axes([.065,.17,.545,.68])
profile=fig.add_axes([.687,.555,.28,.295])
detail=fig.add_axes([.687,.17,.28,.248])
for ax in [plan,profile,detail]:
    ax.set_axisbelow(True)
    ax.grid(color=pale,lw=.8)
    for bar in ax.spines.values():bar.set_color('#cedde4')
plan.set(xlim=(1199,1557),ylim=(773,488),ylabel='Y south   /   m',xlabel='X east   /   m')
plan.set_aspect('equal')
def draw(ax,line,color,**kw):
    ax.plot([p[0] for p in line],[p[1] for p in line],color=color,**kw)
draw(plan,pts,warm,lw=3)
draw(plan,poles,blue,lw=1.8,ls='--',marker='o',ms=5)
draw(plan,bx,wet,lw=2)
d=[0.]
for a,c in zip(pts,pts[1:]):d.append(d[-1]+math.dist(a,c))
assert abs(d[-1]-2-link['lengthM'])<.4
for pad in b['pads']+shoe['pads']:
    x,y,z=pad['center']
    small=pad['small']
    box([x,y,z if small else z-2],2 if small else 4,2 if small else 4,'PIER')
    plan.plot(x,y,'s',ms=4,color=navy)
    j=min(range(len(pts)),key=lambda k:math.hypot(pts[k][0]-x,pts[k][1]-y))
    # Interpolate stations on the long, straight spans.
    def station(a,c):
        u,v=c[0]-a[0],c[1]-a[1]
        return max(0,min(1,((x-a[0])*u+(y-a[1])*v)/(u*u+v*v)))
    for i in [j-1,j]:
        if i<0 or i>=len(d)-1:continue
        a,c=pts[i:i+2]
        r=station(a,c)
        if math.hypot(a[0]+r*(c[0]-a[0])-x,a[1]+r*(c[1]-a[1])-y)<1:
            profile.vlines(d[i]+(d[i+1]-d[i])*r,pad['ground'],a[2]+r*(c[2]-a[2]),color=slate,lw=1)
            break
for x,y,s,col in [(1236,510,'P1  /  Scrap refinery inlet',navy),(1235,557,'L-03  /  Bauxite below',wet),
                  (1331,598,'C3  /  Station tap',blue),(1354,633,'L-01  /  Coal',warm),(1372,661,'Five spans   •   331.1 m',blue),
                  (1401,753,'MN-101   •   Mk.2',navy)]:
    plan.text(x,y,s,size=11,weight='bold',color=col)
profile.plot(d,[p[2] for p in pts],color=warm,lw=2.5)
profile.set(xlabel='Distance from miner including merger   /   m',ylabel='Elevation   /   m',ylim=(85,150))
detail.set(xlim=(1516,1534),ylim=(755,743))
detail.set_aspect('equal')
detail.fill_between([1521,1529],742,750,color='#dce5e9')
draw(detail,pts[:len(shoe['line'])+4],warm,lw=3)
detail.plot(*shoe['merger'][:2],marker='s',ms=14,color=blue)
detail.text(1526.1,747.2,'Merger',size=11,weight='bold')
detail.text(1516.6,752.4,'Mine outlet',size=10,weight='bold')
detail.text(1526,744.6,'To hall',size=10,weight='bold',color=warm)
detail.ticklabel_format(style='plain',useOffset=False)
fig.text(.055,.932,'Coal supply   /   Eastern Dune Forest to P1',size=24,weight='bold')
fig.text(.055,.89,'L-01     /     FIELD DRAWING    05 B        •        World metres     /     North up     /     Installed alignment',size=11,color=slate)
fig.text(.687,.89,'01    /    Conveyor elevation',weight='bold',size=15)
fig.text(.687,.448,'02    /    Intake plan',weight='bold',size=15)
fig.text(.055,.053,'563.5 m of Mk.3 belt    /    23 supports    /    1 merger    /    4 new poles',weight='bold',color=blue,size=12)
fig.text(.967,.053,'60 coal/min    •    Mk.1 inlet and lift',ha='right',size=12,weight='bold',color=warm)
doc.saveas(out/'P1-coal.dxf')
audit=ezdxf.readfile(out/'P1-coal.dxf').audit()
assert not audit.errors and not audit.fixes
fig.savefig(out/'P1-coal.png',dpi=150)
