"""Hamburg and P1. Generate one measured rail and conveyor drawing from p1-asbuilt.mjs."""
import json
import math
from pathlib import Path
import ezdxf
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle

base=Path(__file__).resolve().parents[1]/'planner/runs/p1'
survey=json.loads((base/'l2-freight.json').read_text())
dest=base/'site-cad/P1-freight'
d=ezdxf.new('R2018',setup=True)
d.units=6
ms=d.modelspace()
ink,grey,pale,green,orange,shadow='#163043','#526a7f','#e0e9ed','#047f75','#bd5519','#98aab7'
for name,idx in [('ACTIVE',5),('RESERVED',9),('STEEL',8),('PLATFORM',4),('ALUMINUM',3),('COPPER',30),('LABELS',7),('FOOTINGS',8)]:
    d.layers.add(name,color=idx)
def xyz(p): return (p[0],-p[1],p[2])
def line(points,layer):
    ms.add_polyline3d([xyz(p)for p in points],dxfattribs={'layer':layer})
def label(p,text):
    ms.add_text(text,height=1.3,dxfattribs={'layer':'LABELS'}).set_placement(xyz(p))
def frame(x,y,z,w,h,layer):
    line([[x-w/2,y-h/2,z],[x+w/2,y-h/2,z],[x+w/2,y+h/2,z],[x-w/2,y+h/2,z],[x-w/2,y-h/2,z]],layer)

plt.rcParams.update({'text.color':ink,'axes.labelcolor':grey,'xtick.color':grey,'ytick.color':grey})
fig=plt.figure(figsize=(17,10),facecolor='#f7fafb')
plan=fig.add_axes([.056,.166,.296,.68])
hm=fig.add_axes([.405,.17,.157,.67])
p1=fig.add_axes([.626,.531,.337,.32])
profile=fig.add_axes([.626,.173,.337,.235])
for ax in (plan,hm,p1,profile):
    ax.set_axisbelow(True)
    ax.grid(color=pale,lw=.75)
    ax.tick_params(labelsize=9)
    ax.ticklabel_format(style='plain',useOffset=False)
    for edge in ax.spines.values():edge.set_color('#ced8df')
plan.set(xlim=(500,1750),ylim=(700,-1070),xlabel='X east   /   m',ylabel='Y south   /   m')
hm.set(xlim=(999,1075),ylim=(-727,-912),xlabel='X east   /   m',ylabel='Y south   /   m')
p1.set(xlim=(1258,1425),ylim=(604,501),ylabel='Y south   /   m')
for ax in (plan,hm,p1):ax.set_aspect('equal')
profile.set(xlim=(1258,1425),ylim=(126,195),xlabel='X east   /   m',ylabel='Elevation   /   m')
def draw(ax,pts,col,profile=False,**kw):
    ax.plot([p[0] for p in pts],[p[2 if profile else 1] for p in pts],color=col,**kw)
def note(ax,x,y,text,col=ink,size=10):
    ax.text(x,y,text,size=size,color=col,weight='bold',bbox=dict(facecolor='white',edgecolor='none',alpha=.89,pad=1.2))
distance=0
for n,pts in enumerate(survey['tracks']):
    line(pts,'RESERVED' if n else 'ACTIVE')
    if not n:distance=sum(math.dist(a,b)for a,b in zip(pts,pts[1:]))
    for ax in (plan,hm,p1):draw(ax,pts,shadow if n else ink,lw=1.8,ls='--' if n else '-')
assert 1589<distance<1592
names={'98':'HM-1', '90':'P1', '96':'Load Cu', '93':'Unload Al', '85':'Unload Cu', '88':'Load Al'}
for v in survey['stations']:
    x,y,z=v['at']
    w,h=(32,16) if v['yaw']==90 else (16,32)
    frame(x,y,z,w,h,'PLATFORM')
    key=v['id'][-2:]
    label([x,y,z],names[key])
    ax=hm if y<0 else p1
    ax.add_patch(Rectangle((x-w/2,y-h/2),w,h,ec=shadow,fc=pale,zorder=1))
    ax.text(x,y,names[key],ha='center',va='center',size=9,weight='bold',rotation=0 if y<0 else 90)
    if key in ('90','98'):plan.plot(x,y,'s',ms=7,color=ink)
for a in survey['routes']:
    copper=a['key'].startswith(('cu-','p1-copper'))
    layer,col=('COPPER',orange) if copper else ('ALUMINUM',green)
    for p in a['pads']:frame(*p['center'],4,4,'FOOTINGS')
    for member in a['members']:
        path=[member['p'],member['q']]
        line(path,'STEEL')
        if a['key'].startswith('p1-'):draw(profile,path,shadow,True,lw=.65)
    for v in a['lines']:
        pts=v['pts']
        line(pts,layer)
        for ax in (plan,hm,p1):draw(ax,pts,col,lw=2.5)
        if a['key'].startswith('p1-'):draw(profile,pts,col,True,lw=2.2)
        if v['kind']=='lifts':
            for ax in (hm,p1):ax.plot(*pts[0][:2],marker='s',ms=5,color=col)
    for p in [a['lines'][0]['pts'][0],a['lines'][-1]['pts'][-1]]:
        label(p,a['name'])
    if 'merger' in a:
        frame(*a['merger'],2,2,'ALUMINUM')
        p1.plot(*a['merger'][:2],'D',ms=6,color=green)
note(plan,565,-1002,'Copper smelter',orange)
note(plan,1124,-862,'Hamburg')
note(plan,592,-271,'L2  /  1,590 m')
note(plan,592,-190,'Second track reserved',grey,9)
note(plan,707,557,'Aluminum Works')
note(hm,1002,-867,'Car 1',orange)
note(hm,1002,-801,'Car 2',green)
note(hm,1002,-767,'Sorter',green)
note(hm,1029,-736,'Drop 14 m',green,9)
note(p1,1291,516,'Copper buffer',orange)
note(p1,1381,581,'Sheets',green)
note(p1,1397,595,'Casings',green)
note(profile,1263,176,'+188.2 m',ink,9)
note(profile,1358,175,'Two-stage lift',green)
note(profile,1360,130,'+133 m',grey,9)
fig.text(.047,.932,'L2    /    Hamburg to Aluminum Works',size=24,weight='bold')
fig.text(.048,.895,'07 A   /   FIELD DRAWING      •      World metres, north up      •      Saved spline alignments and station positions',size=11,color=grey)
for x,y,text in [(.056,.862,'01   /   Rail corridor'),(.405,.862,'02   /   Hamburg'),(.626,.862,'03   /   Works'),(.626,.445,'04   /   Works elevation')]:
    fig.text(x,y,text,weight='bold',size=14)
fig.text(.047,.079,'CAR 1     Copper ingots    →    P1   /   10 per min',weight='bold',size=12,color=orange)
fig.text(.405,.079,'CAR 2     Casings   →   1A01   /   60 per min       •       Alclad sheets   →   1A03   /   30 per min',weight='bold',size=12,color=green)
fig.text(.047,.038,'Rates are design demand. Square symbols indicate lifts. The CAD model uses X east, Y north and Z elevation.',size=10,color=grey)
d.saveas(dest.with_suffix('.dxf'))
audit=ezdxf.readfile(dest.with_suffix('.dxf')).audit()
assert not audit.errors and not audit.fixes
fig.savefig(dest.with_suffix('.png'),dpi=150)
print('CAD checks passed',len(ms),'entities')
