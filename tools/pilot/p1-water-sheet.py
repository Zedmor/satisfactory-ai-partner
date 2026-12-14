"""P1 intake and pumping profile in world metres. Run p1-grid.py first."""
import json
import math
from pathlib import Path

import ezdxf
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle

root=Path(__file__).resolve().parents[1]/'planner/runs/p1'
out=root/'site-cad'
read=lambda name: json.loads((root/(name+'.json')).read_text())
w=next(s['water'] for s in read('masterplan')['sites'] if s['id']=='F-P1')
f=w['field']
main=read('main')
state=read('../l2-live/p1-installed')['water']
assert state['intake']==f['actor'] and len(state['lift'])==2
ink,gray,blue,orange,red='#163c50','#627d8e','#007a95','#c3600c','#ad3027'
doc=ezdxf.new('R2018',setup=True)
doc.units=6
space=doc.modelspace()
for name,color in [('WATER',4),('POWER',30),('STAIRS',8),('DECK',9),('PUMP',5),('NOTES',7)]:
    doc.layers.add(name,color=color)
def world(p):
    return p[0],-p[1],p[2]
def note(p,t):
    space.add_text(t,height=1,dxfattribs={'layer':'NOTES'}).set_placement(world(p))
def route(pts,layer):
    space.add_polyline3d(list(map(world,pts)), dxfattribs={'layer':layer})
fig=plt.figure(figsize=(16,10),facecolor='#f6f9fa')
plt.rcParams.update({'text.color':ink,'axes.labelcolor':gray,'xtick.color':gray,'ytick.color':gray})
plan=fig.add_axes([.075,.33,.67,.55])
profile=fig.add_axes([.075,.092,.67,.16])
for ax in (plan,profile):
    ax.grid(color='#e8eef1',linewidth=.8)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():spine.set_color('#c9d6db')
plan.set(xlim=(1224,1403),ylim=(532,440),ylabel='Y south   /   m')
plan.set_aspect('equal',adjustable='box')
plan.xaxis.tick_top()
def pad(x,y,z,a,b,layer='DECK'):
    plan.add_patch(Rectangle((x-a/2,y-b/2),a,b,facecolor='#dce8ec',edgecolor='#9cb0bb',lw=.8))
    route([(x+i*a/2,y+j*b/2,z) for i,j in [(-1,-1),(1,-1),(1,1),(-1,1),(-1,-1)]],layer)
pad(1340,536,132,184,40)
for kit in [read('lake'),main]:
    for p in kit['deck']:pad(*p,8,8)
    for step in kit['path']:pad(*step['p'],4,4,'STAIRS')
for a,b in f['cables']:
    route([a,b],'POWER')
    plan.plot([a[0],b[0]],[a[1],b[1]],ls='--',lw=1.5,color=orange)
for x,y,z in f['poles']:plan.scatter(x,y,s=32,color=orange,zorder=5)
line=f['line']
route(line,'WATER')
plan.plot(*zip(*(p[:2] for p in line)),color=blue,lw=3,zorder=5)
for p in (line[0],line[-1],main['pumps'][0]):
    plan.scatter(*p[:2],s=90,color=blue,edgecolors='white',zorder=6)
for p,label,at in [(line[0],'WX-101   /   Z 97.25',(1356,446)),(line[-1],'Hall   /   Z 133.75',(1253,525)),(main['pumps'][0],'Two pumps   /   X 1334, Y 462',(1277,461))]:
    note(p,label)
    plan.annotate(label,p[:2],at,weight='bold',color=blue,arrowprops=dict(arrowstyle='-',color=blue))
for j,p in enumerate(f['pumps']):
    space.add_circle(world(p),1,dxfattribs={'layer':'PUMP'})
    note([p[0]+2,p[1]+3*j,p[2]],'PU-'+str(101+j)+'   Z '+str(p[2]))
plan.text(1252,503,'West inspection walk   /   +148',weight='bold')
plan.text(1252,508,'Radiation observed here. Check HUD.',color=red)
note([1252,494,148],'Radiation observed - check HUD')
plan.text(1314,526,'P1    /    NORTH GATE',weight='bold')
plan.text(1346,479,'Lake deck   /   +104',weight='bold')
plan.text(1346,508,'Power from station feeder',color=orange)
dist=[0]
for a,b in zip(line,line[1:]):dist.append(dist[-1]+math.dist(a[:2],b[:2]))
profile.plot(dist,[p[2] for p in line],color=blue,lw=3)
profile.set(xlim=(-4,dist[-1]+4),ylim=(90,144),ylabel='Z   /   m',xlabel='Horizontal distance from outlet, before bend allowances   /   m')
for p in f['pumps']:
    x=dist[line.index(p)]
    profile.scatter(x,p[2],s=75,color=orange,zorder=4)
    profile.text(x+4,p[2]-1,'Z '+str(p[2]),weight='bold')
profile.text(6,103,'Intake',weight='bold')
profile.text(186,123,'Hall inlet',weight='bold')
fig.text(.075,.955,'P1    /    Lake intake and process water',weight='bold',size=23)
fig.text(.075,.919,'TITAN FOREST      /      FIELD DRAWING     03         •         World metres     /     North up     /     X east',color=gray,size=11)
y=.85
for title,body in [
    ('01    /    Lake intake','One extractor on circuit 3\n120 m³/min rated capacity\n28 MW including both pumps'),
    ('02    /    Vertical lift','5.75 m to first pump\n17 m between pumps\n13.75 m to the high main'),
    ('03    /    Route',f"Approx. {w['mainM']} m along pipe\n36.50 m total rise\nBlue pipe   /   Orange power"),
    ('04    /    Access','From the north gate, go east\nfor the lake stairs or west\nfor the high inspection walk.'),
    ('05    /    Acceptance','Check both joints and water\nat the refinery. Test sustained\nflow with ore and recycle.')]:
    fig.text(.77,y,title,weight='bold',size=13)
    fig.text(.77,y-.033,body,size=11,va='top',linespacing=1.55)
    y-=.16
out.mkdir(exist_ok=True)
doc.saveas(out/'P1-water.dxf')
audit=ezdxf.readfile(out/'P1-water.dxf').audit()
assert not audit.errors and not audit.fixes
fig.savefig(out/'P1-water.png',dpi=150)
