"""Regenerate the station bypass drawing from the issued feeder and saved connections."""
import json
from pathlib import Path

import ezdxf
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle

runs = Path(__file__).resolve().parents[1]/'planner/runs'
out = runs/'p1/site-cad'
f = json.loads((runs/'p1/feeder.json').read_text())
saved = json.loads((runs/'l2-live/p1-installed.json').read_text())
assert saved["feeder"]["connected"] == 9
assert any(t["name"] == f["name"] and t["cost"] == f["cost"] for t in saved["stamps"])
doc=ezdxf.new("R2018",setup=True)
doc.units=6
space=doc.modelspace()
for name,color in [('HV',30),('DECK',5),('STAIR',4),('FOOT',8),('STEEL',9),('GUARD',2),('FIELD',1)]:
    doc.layers.add(name,color=color)
ink,steel,water,cable,hazard = '#19384c','#648598','#007873','#cc670b','#b62e26'
fig,(plan,elev)=plt.subplots(1,2,figsize=(17,9),dpi=144)
fig.subplots_adjust(left=.06,bottom=.22,top=.8,right=.96,wspace=.18)
fig.text(.06,.93,'HAMBURG    /    P1 ALUMINUM WORKS                               ELEC   ·   E-01',fontsize=12,color=steel,weight='bold')
fig.text(.06,.864,'Station feeder and stair access',fontsize=26,color=ink,weight='bold')
fig.text(.96,.88,'AS BUILT     /     CIRCUIT 3     /     METRES',ha='right',color=water,fontsize=12,weight='bold')
for ax,title in [(plan,'01    Plan    /    north up'),(elev,'02    Elevation    /    looking north')]:
    ax.set_title(title,loc='left',fontsize=13,color=ink,pad=12)
    ax.set_xlim(1224,1337)
    ax.set_ylim((613,540) if ax is plan else (88,211))
    ax.grid(color='#e0eaee',linewidth=.65)
    ax.set_axisbelow(True)
    ax.set_xlabel('World X   (m)',color=ink)
    ax.set_ylabel(('World Y' if ax is plan else 'Elevation Z')+'   (m)',color=ink)
    ax.tick_params(colors=steel,length=0,pad=6)
    for sp in ax.spines.values():
        sp.set_visible(False)

def edge(a,b,key):
    space.add_line((a[0],-a[1],a[2]),(b[0],-b[1],b[2]),dxfattribs={'layer':key})

def rect(p,w,h,key,color):
    x,y,z=p
    pts=[(x+w*i/2,y+h*j/2,z) for i,j in [(-1,-1),(1,-1),(1,1),(-1,1)]]
    for a,b in zip(pts,pts[1:]+pts[:1]):
        edge(a,b,key)
    plan.add_patch(Rectangle((x-w/2,y-h/2),w,h,fc=color,ec='white',lw=.55))
for member in f['members']:
    a,b=member['p'],member['q']
    edge(a,b,'STEEL')
    elev.plot([a[0],b[0]],[a[2],b[2]],lw=1.5,color=steel)
for pad in f['pads']:
    x,y,z=pad['center']
    w,h=(2,1) if pad['small'] else (8,4)
    elev.add_patch(Rectangle((x-w/2,z-h/2),w,h,color=ink))
    rect([x,y,z],w,w,'FOOT','#d6e2e7')
for x,y,z in f['deck']:
    rect([x,y,z],8,8,'DECK','#abc6d4')
    elev.plot([x-4,x+4],[z,z],lw=3,color=ink)
for tile in f['path']:
    x,y,z=tile['p']
    rise=4 if tile['kind']=='Stairs' else 0
    rect([x,y,z],4,4,'STAIR',water)
    elev.plot([x-2,x+2],[z,z+rise],lw=3,color=water)
for g in f['guards']:
    x,y,z=g['x'],g['y'],g['z']
    dx,dy=(2,0) if g['yaw'] else (0,2)
    edge([x-dx,y-dy,z+1],[x+dx,y+dy,z+1],'GUARD')
for x,y,z in f['poles'][1:-1]:
    edge([x,y,z-7],[x,y,z],'HV')
    elev.plot([x,x],[z-7,z],color=cable,lw=2)
for a,b in zip(f['poles'],f['poles'][1:]):
    edge(a,b,'HV')
for ax,j in [(plan,1),(elev,2)]:
    ax.plot([v[0] for v in f['poles']],[v[j] for v in f['poles']],lw=2.4,marker='o',ms=5,color=cable)
plan.add_patch(Rectangle((1272,567),48,34,fc='#e8eff1',ec=steel,zorder=-1))
plan.text(1296,586,'P1  /  freight terminal',ha='center',color=ink)
plan.text(1264,555,'13 stair flights',color=water,ha='center',weight='bold')
plan.text(1249,549,'West hall opening',color=ink)
plan.annotate('Radiation observed',xy=(1234.25,560),xytext=(1227,580),color=hazard,weight='bold',arrowprops=dict(arrowstyle='->',color=hazard))
space.add_text('Radiation observed - check HUD',height=.8,dxfattribs={'layer':'FIELD'}).set_placement((1234,-561,132))
elev.text(1310,205,'Station +202',color=cable,ha='center',weight='bold')
elev.text(1250,145,'+139',color=cable,ha='right',weight='bold')
elev.text(1279,112,'Hall floor +132 m',color=ink,weight='bold',ha='center')
elev.text(1279,107,'Service deck +183.2 m',color=ink,ha='center')
fig.text(.06,.12,'5 spans   /   4 new poles   /   9 machines connected',fontsize=14,weight='bold',color=ink)
fig.text(.06,.074,'Amber lines join measured sockets. Cable sag is omitted. Use the east end of the station to reach the upper deck.',fontsize=11,color=steel)
fig.text(.96,.12,'Check radiation before using the west landing.',ha='right',color=hazard,fontsize=12,weight='bold')
fig.savefig(out/'P1-feeder.png')
doc.saveas(out/'P1-feeder.dxf')
assert not ezdxf.readfile(out/'P1-feeder.dxf').audit().has_errors
