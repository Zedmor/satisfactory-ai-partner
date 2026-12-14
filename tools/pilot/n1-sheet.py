"""Issue N1 from verified power sockets and measured well positions, game metres."""
from pathlib import Path
import json
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import ezdxf

base=Path(__file__).resolve().parents[1]/'planner/runs/n1'
data=json.loads((base/'commission/as-built.json').read_text())
cad=base/'site-cad'
cad.mkdir(exist_ok=True)
doc=ezdxf.new('R2010',setup=True)
doc.units=6
model=doc.modelspace()
for layer,color in [('POWER',3),('TOWER',5),('GAS',4),('CORE',30)]:
    doc.layers.add(layer,color=color)
def north(p):return (p[0],-p[1],p[2])
def tag(t,x,y,z,h):
    model.add_text(t,height=h).set_placement((x,-y,z))
ink,teal,amber,bg,muted='#f4f7fb','#47e2c0','#ffbc59','#0b1926','#bed3e3'
fig=plt.figure(figsize=(16,9),facecolor=bg)
def panel(r,x,y):
    a=fig.add_axes(r,facecolor='#12293b')
    a.set_xlim(*x);a.set_ylim(*y);a.set_aspect('equal')
    a.tick_params(colors=muted,labelsize=11);a.grid(color='#446073',alpha=.55)
    for s in a.spines.values():s.set_visible(False)
    return a
ax=panel([.045,.115,.425,.715],(750,1320),(1110,500))
local=panel([.485,.39,.467,.443],(790,901),(1063,981))
for w in data['wires']:
    pts=w['xyz']
    model.add_line(*map(north,pts),dxfattribs={'layer':'POWER'})
    for a in (ax,local):a.plot(*list(zip(*pts))[:2],color=teal,lw=2.7)
for i,p in enumerate(data['placements']):
    x,y,z=p['xyz']
    tower=1<=i<=5
    layer='TOWER' if tower else ('CORE' if i==0 else 'GAS')
    name=('T0'+str(i)) if tower else ('N1' if i==0 else 'FS-'+p['node'][-2:])
    radius=5 if tower else (10 if i==0 else 2.5)
    model.add_circle(north((x,y,z)),radius,dxfattribs={'layer':layer})
    tag(name+'  Z%.2f'%z,x+radius+1,y,z,1.5)
    color=ink if tower else amber
    if i<6:
        ax.scatter(x,y,marker='s' if tower else 'o',s=75,color=color,zorder=3)
        ax.annotate(name,(x,y),xytext=(14,4) if i!=1 else (-44,0),textcoords='offset points',color=color,weight='bold',size=13)
    if i==5 or not tower:
        local.add_patch(plt.Circle((x,y),radius,ec=color,fc=bg,lw=2))
        local.text(x,y+radius+5,name,ha='center',weight='bold',color=color,size=12)
for g in data['gas']:
    p=[g['port'][k]/100 for k in 'xyz']
    model.add_point(north(p),dxfattribs={'layer':'GAS'})
    local.scatter(*p[:2],color=amber,marker='^',s=55,zorder=4)
    local.annotate('',(p[0],p[1]-7),p[:2],arrowprops={'arrowstyle':'->','color':amber,'lw':2})
ax.text(1252,546,'P1',ha='center',color=teal,weight='bold',size=14)
ax.scatter(1252,562,s=65,color=teal)
tag('N1    GAME METRES   /   Y = -SOUTH   /   POINTS = OPEN SOCKETS',820,530,0,6)
doc.set_modelspace_vport(height=630,center=(1050,-804))
doc.saveas(cad/'N1.dxf')
def text(x,y,t,size,color=ink):
    fig.text(x,y,t,weight='bold',fontsize=size,color=color)
text(.051,.92,'N1    /    Nitrogen well and P1 feeder',26)
text(.052,.865,'01    /    As built     •     '+str(round(data['length']))+' m across six power spans',15,teal)
text(.559,.865,'02    /    North-facing outlets',15,amber)
text(.489,.325,'50% clock     /     60 MW     /     Circuit 3',19)
text(.489,.258,'Local capacity     2 × 60 m³/min',17,teal)
text(.489,.20,'P1 delivery           0 m³/min',17,amber)
text(.489,.141,'Header, long pipeline and blenders outstanding',13,muted)
text(.05,.038,'NORTH UP    /    GAME METRES    /    '+data['save']+'    /    SHA-256   '+data['hash'][:16],11,muted)
fig.savefig(cad/'N1.png',dpi=120)
