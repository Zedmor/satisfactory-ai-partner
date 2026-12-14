"""P1 L-02. As-built alignment, 3D steelwork, hall interface and circuit 3."""
from pathlib import Path
import json
import math
import ezdxf
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle

root=Path(__file__).resolve().parents[1]/'planner/runs/p1'
out=root/'site-cad/P1-quartz'
def load(key):
    return json.loads((root/(key+'.json')).read_text())
master=load('masterplan')
kit=load('quartz')
saved=load('../l2-live/p1-installed')
asbuilt=saved['quartz']
stamp=next(x for x in saved['stamps'] if x['name']==kit['name'])
assert stamp['cost']==kit['cost'] and stamp['objects']==kit['entities']
links={x['id']:x for x in master['links']}
belt,power=links['L-02'],links['PL-OP-03-Ra']
pts,poles=belt['points'],power['points']
assert poles==kit['poles'] and len(asbuilt['supply'])==len(poles)
assert abs(belt['lengthM']-asbuilt['metres'])<.1 and len(asbuilt['targets'])==3
assert pts[0]==kit['start'] and pts[-2:]==[kit['tip'],kit['end']]
doc=ezdxf.new('R2018',setup=True)
doc.units=6
space=doc.modelspace()
for layer,col in [('MK3',30),('FOUNDATION',8),('STEEL',9),('ANNO',7),('MERGER',5),('POWER',4),('MINE',3)]:
    doc.layers.add(layer,color=col)
def xyz(p):return p[0],-p[1],p[2]
def line(a,layer):space.add_polyline3d([xyz(p) for p in a],dxfattribs={'layer':layer})
def note(p,t):space.add_text(t,height=.8,dxfattribs={'layer':'ANNO'}).set_placement(xyz(p))
def box(center,w,d,h,layer):
    x,y,z=center
    base=[(x+i*w/2,y+j*d/2,z) for i,j in [(-1,-1),(-1,1),(1,1),(1,-1)]]
    top=[(a,b,z+h) for a,b,z in base]
    for ring in [base,top]:line(ring+ring[:1],layer)
    for a,b in zip(base,top):line([a,b],layer)
line(pts[:-1],'MK3')
line(poles,'POWER')
for x,y,z in poles[1:-1]:line([[x,y,z-7],[x,y,z]],'POWER')
for m in kit['members']:line([m['p'],m['q']],'STEEL')
x,y,z=kit['merger']
box([x,y,z-1],2,2,2,'MERGER')
q=next(s for s in master['sites'] if s['id']=='OP-03-Ra')
box([q['x'],q['y'],q['z']],*q['installedMiner']['size'],'MINE')
note(pts[0],'OP-03-Ra / Quartz / Mk.2')
note(pts[-1],'P1 / Mk.1 inlet / 60 per min')
d=[0.]
for a,b in zip(pts,pts[1:]):d.append(d[-1]+math.dist(a,b))
assert abs(d[-2]-kit['length'])<.4
ink,blue,gray,pale,orange='#153248','#126581','#537287','#e3ebf0','#bc500c'
plt.rcParams.update({'text.color':ink,'axes.labelcolor':gray,'xtick.color':gray,'ytick.color':gray})
fig=plt.figure(figsize=(16,10),facecolor='#f7fafb')
ax=fig.add_axes([.062,.17,.55,.68])
pf=fig.add_axes([.69,.55,.27,.29])
detail=fig.add_axes([.69,.17,.27,.24])
for a in [ax,pf,detail]:
    a.set_axisbelow(True)
    a.grid(color=pale,lw=.8)
    for bar in a.spines.values():bar.set_color('#cedde4')
ax.set(xlim=(1180,1980),ylim=(560,-85),ylabel='Y south   /   m',xlabel='X east   /   m')
ax.set_aspect('equal')
def draw(a,data,color,**kw):a.plot(*zip(*[p[:2] for p in data]),color=color,**kw)
draw(ax,pts,orange,lw=4)
draw(ax,poles,blue,lw=1.6,ls='--',marker='o',ms=5)
for pad in kit['pads']:
    x,y,z=pad['center']
    size=4 if pad['small'] else 8
    box([x,y,z if size==4 else z-2],size,size,size/2,'FOUNDATION')
    ax.plot(x,y,'s',ms=3,color=ink)
    best=(math.inf,0,0)
    for i,(a,b) in enumerate(zip(pts,pts[1:])):
        u,v=b[0]-a[0],b[1]-a[1]
        r=max(0,min(1,((x-a[0])*u+(y-a[1])*v)/(u*u+v*v)))
        best=min(best,(math.hypot(a[0]+r*u-x,a[1]+r*v-y),d[i]+r*(d[i+1]-d[i]),a[2]+r*(b[2]-a[2])))
    dist,s,h=best
    if dist<1:pf.vlines(s,pad['ground'],h,color=gray,lw=1)
for x,y,t,c in [(1295,530,'P1  /  West merger',ink),(1353,479,'C3  /  Lake tap',blue),
                (1405,265,'L-02  /  Raw quartz',orange),(1404,336,f"15 spans   •   {power['lengthM']:,.1f} m",blue),
                (1640,-45,'OP-03-Ra   /   Titan Forest',ink),(1650,-14,'Pure node   •   240/min',gray)]:
    ax.text(x,y,t,color=c,size=11,weight='bold')
pf.plot(d,[p[2] for p in pts],color=orange,lw=2.5)
pf.set(xlabel='Distance from mine   /   m',ylabel='Elevation   /   m',ylim=(85,165))
detail.set(xlim=(1235,1253),ylim=(522,511))
detail.set_aspect('equal')
detail.add_patch(Rectangle((1248,516),6,7,color='#dce5e9'))
draw(detail,pts,orange,lw=3)
detail.plot(1247.5,518,marker='s',ms=16,color=blue)
detail.text(1241,513,'Z +140 m',weight='bold')
detail.text(1240.5,520.7,'Merger',weight='bold')
detail.text(1249,518.35,'Mk.1',weight='bold')
detail.ticklabel_format(style='plain',useOffset=False)
fig.text(.055,.932,'Raw quartz   /   Titan Forest to P1',size=24,weight='bold')
fig.text(.055,.89,'L-02     /     FIELD DRAWING    06 A        •        World metres     /     North up     /     Verified in save',size=11,color=gray)
fig.text(.69,.89,'01    /    Conveyor elevation',weight='bold',size=15)
fig.text(.69,.448,'02    /    Hall inlet',weight='bold',size=15)
fig.text(.055,.053,f"{belt['lengthM']:,.1f} m of Mk.3 belt    /    {len(kit['pads'])} footings    /    1 merger    /    {power['poles']} new poles",weight='bold',color=blue,size=12)
fig.text(.96,.053,'Mk.1 inlet limit    •    60/min across three constructors',ha='right',size=12,weight='bold',color=orange)
doc.saveas(out.with_suffix('.dxf'))
audit=ezdxf.readfile(out.with_suffix('.dxf')).audit()
assert not audit.errors and not audit.fixes
fig.savefig(out.with_suffix('.png'),dpi=150)
