"""C2 field sheet, world XYZ in metres with north-positive Y in the DXF."""
from pathlib import Path
import json,ezdxf
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle
root=Path(__file__).resolve().parents[1]/'planner/runs/c2'
def read(key):return json.loads((root/'commission'/(key+'.json')).read_text())
core,frame,stairs=map(read,['core','frame','stair'])
pj=json.loads((root/'project.json').read_text())
out=root/'site-cad'
doc=ezdxf.new('R2010',setup=True);doc.units=6
cad=doc.modelspace()
fig=plt.figure(figsize=(16,10),facecolor='#0b1825')
fg,muted,sky,teal,orange,steel='#f1f6ff','#a0b7c9','#73c9ff','#59e3c1','#ffbd5a','#49667e'
def label(x,y,t,size=12,color=fg,weight='normal'):
 fig.text(x,y,t,fontsize=size,color=color,fontweight=weight,family='DejaVu Sans')
def plot(x,y,w,h,ymin,ymax):
 a=fig.add_axes([x,y,w,h]);a.set_facecolor('#102233')
 a.set(xlim=(-754,-646),ylim=(ymin,ymax))
 a.set_xticks(range(-652,-753,-8))
 a.tick_params(colors=muted,labelsize=9,length=0,pad=5)
 a.grid(color='#1a3246',lw=.6);a.set_axisbelow(True)
 for b in a.spines.values():b.set_visible(False)
 return a
plan=plot(.056,.475,.70,.35,812,870)
section=plot(.056,.158,.70,.205,141,174)
section.set_yticks([144,151,160,167])
def line(layer,pts,col,w=1,mode='plan'):
 if layer not in doc.layers:doc.layers.add(layer,color=dict(FRAME=8,STAIR=4,DECK=7,PLANT=3,STOCK=4,FEED=2)[layer])
 cad.add_polyline3d([(x,-y,z)for x,y,z in pts],dxfattribs={'layer':layer})
 if mode in ('plan','both'):plan.plot([v[1]for v in pts],[v[0]for v in pts],color=col,lw=w)
 if mode in ('side','both'):section.plot([v[1]for v in pts],[v[2]for v in pts],color=col,lw=w)
def box(x,y,z,sx,sy,tag,col,group):
 pts=[(x+i*sx/2,y+j*sy/2,z)for i,j in [(-1,-1),(-1,1),(1,1),(1,-1),(-1,-1)]]
 line(group,pts,col,1.4)
 plan.add_patch(Rectangle((y-sy/2,x-sx/2),sy,sx,color=col,alpha=.14))
 plan.text(y,x,tag,ha='center',va='center',color=col,fontsize=9,weight='bold')
 cad.add_text(tag,dxfattribs={'height':.75,'layer':group}).set_placement((x,-y,z))
label(.055,.938,'C2     /     HAMBURG     +     CONSTRUCTION SERVICES',13,teal,'bold')
label(.055,.875,'Cable production above C1',30,fg,'bold')
label(.743,.93,'FIELD ISSUE    01     /     METRES',12,muted,'bold')
label(.056,.839,'01     UPPER FLOOR      /      ←  NORTH      /      EAST  ↑',10,muted,'bold')
label(.056,.385,'02     WEST ELEVATION      /      LEVELS IN WORLD METRES',10,muted,'bold')
bounds=pj['packages'][0]['footprint']
assert bounds==dict(x0=832,x1=856,y0=-752,y1=-648,z=160)
for x0,x1,z,col in [(824,864,144,steel),(832,856,160,fg)]:
 line('DECK',[(x0,-648,z),(x1,-648,z),(x1,-752,z),(x0,-752,z),(x0,-648,z)],col,1.5,'both')
for b in frame['members']+stairs['members']:
 line('FRAME',[b['p'],b['q']],steel,1,'side')
for i,(recipe,(x,y,z)) in enumerate(core['machines'],1):
 c=teal if 'Wire' in recipe else sky
 box(x,y,z,9,7,'CN '+str(100+i),c,'PLANT')
 section.add_patch(Rectangle((y-3.5,z),7,6,color=c,alpha=.55))
for i,(x,y,z) in enumerate(core['bins'],1):
 box(x,y,z,10,5,'S'+str(100+i),orange,'STOCK')
 section.add_patch(Rectangle((y-2.5,z),5,8,color=orange,alpha=.55))
for a in stairs['path']:
 x,y,z=a['p']
 line('STAIR',[(x-2,y-2,z),(x+2,y-2,z),(x+2,y+2,z),(x-2,y+2,z),(x-2,y-2,z)],teal,.9)
line('STAIR',[(824,-660,144),(818,-660,144),(818,-662,144),(818,-678,160),(818,-680,160),(826,-680,160),(826,-676,160),(832,-676,160)],teal,2.2,'both')
line('FEED',[(863,-649.5,151),(855,-663.5,167)],orange,2.5,'both')
plan.text(-690,818,'WEST STAIR     +16 m',fontsize=10,color=teal,va='center')
plan.text(-686,860,'C1 BELOW    /    +144 m',fontsize=10,color=muted,va='center')
for y,title,lines,color in [
 (.792,'01     Inbound',('ST-101  ·  Copper ingots','842, −731.5, 160','60 / factory minute'),orange),
 (.615,'02     Conversion',('CN 101–104  ·  Wire ×4','120 wire / minute','CN 105–106  ·  Cable ×2'),teal),
 (.438,'03     Outbound',('ST-102  ·  Cable','842, −740.5, 160','60 / min  →  HM-1  1B01'),sky),
 (.261,'04     Utilities',('Circuit 3  ·  24 MW','Allow 30 MW with margin','No water required'),orange)]:
 label(.787,y,title,14,color,'bold')
 for j,t in enumerate(lines):label(.787,y-.036*(j+1),t,11)
label(.055,.077,'C1 gate  (824, −660, 144)     →     Four flights north     →     C2 landing  (832, −676, 160)',14,fg,'bold')
label(.055,.038,'Equipment symbols show placement centres. Rates are design values. Inter-site transfers use the pilot mod. DXF Y is north-positive. Enclosure deferred.',10,muted)
fig.savefig(out/'C2.png',dpi=140)
doc.saveas(out/'C2.dxf')
assert not ezdxf.readfile(out/'C2.dxf').audit().errors
