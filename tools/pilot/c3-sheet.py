"""Installed C3. Use the saved placement release for both the field sheet and CAD."""
import json
from pathlib import Path
import ezdxf
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

root = Path(__file__).resolve().parents[1] / "planner/runs/c3"
out = root / "site-cad"
out.mkdir(exist_ok=True)
project = json.loads((root / 'project.json').read_text())
hall = json.loads((root / 'commission/hall.json').read_text())
site, grid = project['packages']
mine = site['mine']
assert len(hall['machines']) == 16 and len(hall['bins']) == 3
assert len(grid['points']) == len(mine['poles']) == 3
bg, ink, muted, mint, gold, blue = '#091826','#eaf3fb','#99b9ce','#54e2b5','#ffc26b','#62c9ff'
fig = plt.figure(figsize=(16,10), facecolor=bg)
ax = fig.add_axes([.035,.257,.93,.612], aspect='equal')
ax.set(xlim=(1267,1558), ylim=(-31,124))
ax.axis('off')
doc = ezdxf.new('R2010', units=ezdxf.units.M)
space = doc.modelspace()
for name, color in [('BASE',8),('PORTAL',4),('PLANT',3),('DOCK',5),('518-ORE',30),('W1-POWER',2),('NOTES',7)]:
    doc.layers.add(name,color=color)


def trace(layer, pts, color, lw=1, *, fill=None):
    # Keep 3D centre lines in CAD. Game Y increases south.
    xy = [(x,-y,z) for x,y,z in pts]
    space.add_polyline3d(xy,dxfattribs={'layer':layer})
    x,y,_ = zip(*xy)
    if fill:
        ax.fill(x,y,color=fill,zorder=0)
    ax.plot(x,y,c=color,lw=lw,solid_capstyle='round')


def mark(layer, point, w, h, color, face):
    x,y,z = point
    trace(layer,[(x+i*w/2,y+j*h/2,z) for i,j in ((1,1),(1,-1),(-1,-1),(-1,1),(1,1))],color,fill=face)


def note(x,y,s,color=ink,sz=9):
    ax.text(x,y,s,fontsize=sz,c=color,va='center',weight='bold')
    space.add_text(s,height=sz*.23,dxfattribs={'layer':'NOTES','insert':(x,y,188)})


def heading(x,y,s,color=ink,sz=11):
    fig.text(x,y,s,fontsize=sz,color=color,va='center',weight='bold')


heading(.05,.946,'C3   /   Eastern iron works',sz=25)
heading(.05,.896,'FIELD RECORD     /     '+project['meta']['save']['saved'][:16].replace('T',' ')+' UTC     /     WORLD METRES     /     NORTH UP',muted)
heading(.766,.943,'IN COMMISSIONING',gold,15)
heading(.766,.898,'CIRCUIT 3    /    W1 NORTH',muted)
mark('PORTAL',(1416,-12,188),240,40,blue,'#112e40')
for p in site['serviceWalk']['pads']:
    mark('BASE',p['center'],2,2,muted,'#263d50')
for m in site['serviceWalk']['members']:
    trace('PORTAL',[m['p'],m['q']],'#355365',.6)
for i,pt in enumerate(hall['bins']):
    mark('DOCK',pt,5,8,blue,'#16507b')
    note(pt[0]-2,pt[1]*-1,str(101+i),ink,6)
for recipe,pt in hall['machines']:
    mark('PLANT',pt,6,9,mint,'#13514b')
for x,title in [(1302,'DOCKS'),(1334,'SMELT'),(1375,'PLATES'),(1417,'RODS'),(1450,'FRAMES'),(1477,'R. PLATE'),(1513,'SCREWS')]:
    note(x,21,title,ink,8)
mark('PLANT',mine['xyz'],10,14,mint,'#13514b')
trace('518-ORE',mine['line'],gold,2)
for line in (mine['poles'],grid['points']):
    trace('W1-POWER',line,blue,1.7)
    for x,y,z in line:
        ax.scatter([x],[-y],s=30,c=blue,zorder=4)
        space.add_point((x,-y,z),dxfattribs={'layer':'W1-POWER'})
note(1294,-18,'518   /   PURE IRON     +156.05     /     Mk.3 BELT + LIFT TO 101',gold)
note(1281,46,'WEST MAST   +172',blue)
note(1493,115,'W1 FEEDER   +176',blue)
note(1493,102,'NORTH POLE   +175',blue)
note(1390,41,'240 x 40 m    /    DECK +188    /    YAW 180 deg',muted)
note(1274,112,'01     /     Installed equipment',ink,16)
note(1274,100,'16 process machines     /     3 docks     /     4 power spans',muted,10)
for x,title,line in [(1274,'101   /   RECEIVE','Iron Ore     114/min'),(1341,'102   /   DISPATCH','Modular Frame     4/min'),(1413,'103   /   OVERFLOW','Iron Plate     12/min')]:
    note(x,79,title,blue,10)
    note(x,68,line,ink,11)
note(1274,57,'Design rates. Surplus plates leave after the frame line has filled.',muted)
ax.plot([1500,1520],[-16,-16],color=ink,lw=2)
note(1523,-16,'20 m')
fig.add_artist(Rectangle((.05,.252),.90,.001,transform=fig.transFigure,color='#355365'))
for x,title,lines,color in [
    (.05,'02   /   Supply',('120 ore/min from miner 518','114 ingots/min at design load','137.75 MW budget with margin'),mint),
    (.356,'03   /   Dispatch',('Frames to heavy frame manufacturer','Inventory transfers via Foreman','Full surplus stacks to HM-1'),blue),
    (.679,'04   /   Outstanding',('Permanent access and edge guards','91 window panels deferred','Verify sustained delivery under load'),gold)]:
    heading(x,.209,title,color,15)
    for i,line in enumerate(lines):
        heading(x,.158-.037*i,line,muted,10)
fig.savefig(out/'C3.png',dpi=145)
plt.close(fig)
doc.saveas(out/'C3.dxf')
assert not ezdxf.readfile(out/'C3.dxf').audit().errors
