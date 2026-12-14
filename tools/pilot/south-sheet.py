"""South G3 field issue. Coordinates are world metres. North is up."""
import json
from pathlib import Path
import ezdxf
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle
root=Path(__file__).resolve().parents[1]/'planner/runs/r1'
g=json.loads((root/'g3.json').read_text())
receipt=root/'g3-asbuilt.json'
built=receipt.exists() and all(json.loads(receipt.read_text())[k]==g[k] for k in ('name','stamp','field'))
assert g['center']==[614,-625,116] and g['yaw']==-90
out=root/'site-cad'
doc=ezdxf.new('R2018',setup=True)
doc.units=6
m=doc.modelspace()
for name,color in [('EXIST',8),('G3',3),('FUEL',5),('POWER',30),('FIELD',1),('NOTES',7)]:
    doc.layers.add(name,color=color)
fig=plt.figure(figsize=(16,9),facecolor='#f5f7f6')
ink='#102e43'
muted='#466173'
blue='#007a94'
orange='#ae5905'
green='#006d58'
red='#b23e38'
def text(x,y,s,n=12,c=ink,w='normal'):
    fig.text(x,y,s,size=n,color=c,weight=w,va='top')
text(.055,.955,'HAMBURG   /   POWER OPERATIONS                                      R1   •   SUPPORTING WORKS',12,muted,'bold')
text(.055,.902,'South utility deck    /    G3 fuel generator',26,ink,'bold')
text(.944,.93,'G3   /   01',13,green,'bold')
ax=fig.add_axes([.067,.145,.545,.655],facecolor='white')
ax.set_aspect('equal')
ax.set_xlim(558,626)
ax.set_ylim(-586,-638)
ax.set_xticks(range(560,625,8))
ax.set_yticks(range(-636,-587,8))
ax.tick_params(colors=muted,labelsize=10,length=0,pad=6)
ax.spines[:].set_visible(False)
def shape(x,y,w,h,label='',new=False):
    layer='G3' if new else 'EXIST'
    edge=green if new else muted
    ax.add_patch(Rectangle((x,y),w,h,edgecolor=edge,linewidth=2 if new else 1,
        facecolor='#c4efe3' if new else '#e3eaed' if label else '#fbfcfc'))
    m.add_lwpolyline([(x,-y),(x+w,-y),(x+w,-y-h),(x,-y-h)],close=True,dxfattribs={'layer':layer,'elevation':116})
    if label:
        ax.text(x+w/2,y+h/2,label,ha='center',va='center',fontsize=11,color=edge,weight='bold')
        m.add_text(label.replace('\n',' '),height=.78,dxfattribs={'layer':layer}).set_placement((x+1,-y-h/2,116))
shape(560,-636,64,48)
for x in range(568,624,8):ax.plot([x,x],[-636,-588],lw=.6,c='#d4e1e6')
for y in range(-628,-588,8):ax.plot([560,624],[y,y],lw=.6,c='#d4e1e6')
shape(571,-635,10,22,'Fuel\nrefinery')
shape(582,-609,20,20,'G1\n250 MW')
shape(602,-609,20,20,'G2\n250 MW')
shape(604,-635,20,20,'G3\n+250 MW',True)
ax.text(573,-598,'Resin\nsink',ha='center',va='center',color=muted)
def line(pts,color,layer):
    ax.plot(*zip(*[p[:2] for p in pts]),color=color,lw=2.4,marker='o',ms=4,ls='--' if layer=='FIELD' else '-')
    m.add_polyline3d([(x,-y,z) for x,y,z in pts],dxfattribs={'layer':layer})
line(g['run'],blue,'FUEL')
line(g['power'],orange,'POWER')
line(g['fieldPipe'],red,'FIELD')
line(g['fieldWire'],red,'FIELD')
for x,y in [(585,-629),(603,-616),(592,-612)]:
    ax.scatter(x,y,s=25,color=ink,zorder=5)
    m.add_circle((x,-y,116),.3,dxfattribs={'layer':'EXIST'})
ax.text(591,-616,'7 m',color=red,ha='right',fontsize=11,weight='bold')
ax.text(592,-626.2,'Fuel  +117.75',color=blue,fontsize=10,weight='bold')
ax.text(605,-610.25,'Power  +123',color=orange,fontsize=10,weight='bold')
ax.annotate('N',xy=(564,-634),xytext=(564,-627),arrowprops=dict(arrowstyle='-|>',color=ink),ha='center',fontsize=13,color=ink)
text(.64,.792,('AS BUILT' if built else 'PROPOSED')+'    /    ONE Mk.2 STAMP',13,green,'bold')
text(.64,.742,'HUB-South-G3',21,ink,'bold')
text(.64,.682,'Origin    608, −624, 116 m     /     yaw 0°\nMachine    614, −625, 116 m     /     inlet west',12,muted)
text(.64,.59,'01    Field connections',15,ink,'bold')
text(.64,.543,('Red dashes show the two installed links.\n7 m Mk.1 pipe at X 592 and 2.6 m cable\nfrom 603, −616. Used 2 sheets and 1 cable.' if built else
    'Fit a 7 m Mk.1 pipe at X 592. Connect the\nexisting pole at 603, −616 to the first pole.'),12,muted)
text(.64,.426,'02    Oil allocation',15,ink,'bold')
text(.64,.378,'Crude at 115% supplies 276 m³/min.\nFuel at 150% needs 90 m³/min of crude.\nAllow 180 for plastics and rubber, leaving 6\nfor packaging on average. Check the buffer.',12,muted)
text(.64,.245,'03    Acceptance',15,ink,'bold')
text(.64,.2,'Prove 60 m³/min of fuel and 45 resin/min.\nCheck 750 MW sustained across all three\nunits before releasing the R1 hall.',12,muted)
issue='AS BUILT' if built else 'DESIGN'
text(.056,.07,f'G3     /     {issue}      •      XYZ world metres      •      North up      •      DXF uses east and north axes',11,muted,'bold')
m.add_text(f'G3 {issue} - SOUTH DECK / 7 m joint and field cable shown on FIELD',height=1.2,dxfattribs={'layer':'NOTES'}).set_placement((560,639,116))
doc.saveas(out/'G3.dxf')
fig.savefig(out/'G3.png',dpi=130)
assert not ezdxf.readfile(out/'G3.dxf').audit().errors
