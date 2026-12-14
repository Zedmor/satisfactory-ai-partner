"""Installed O2-A deck and process line. Coordinates in metres, CAD north-positive."""
import json
from pathlib import Path
import ezdxf
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle
root=Path(__file__).resolve().parents[1]/'planner/runs/o2'
read=lambda f:json.loads((root/'commission'/(f+'.json')).read_text())
frame=read('frame')
issue=read('process')
rec=read('verified-plant')
assert sum(x['count'] for x in rec['checks'])==266
assert read('placed-Process')['pose']==issue['anchor']+[90]
doc=ezdxf.new('R2010',setup=True)
doc.units=6
model=doc.modelspace()
for layer,i in [('PIERS',8),('GRILLAGE',4),('DECK',7),('PLASTIC',30),('RESIDUE',2),('CRUDE',5),('FUEL',3),('NOTES',7),('STORAGE',6)]:
    doc.layers.add(layer,color=i)
def xyz(p):
    x,y,z=p
    return x,-y,z
def box(layer,c,w,d,txt=''):
    x,y,z=xyz(c)
    model.add_polyline3d([(x+i*w/2,y+j*d/2,z) for i,j in [(-1,-1),(1,-1),(1,1),(-1,1),(-1,-1)]],dxfattribs={'layer':layer})
    if txt:model.add_text(txt,height=1,dxfattribs={'layer':'NOTES'}).set_placement((x-w/2+.35,y,z))
for p in frame['pads']:box('PIERS',p['center'],8,8)
for p in frame['members']:model.add_line(xyz(p['p']),xyz(p['q']),dxfattribs={'layer':'GRILLAGE'})
for p in frame['slab']:box('DECK',p,8,8)
ink='#eff7ff';sub='#b8cddd';blue='#64bafa';gold='#ffb95f';green='#4ce2bb';grey='#758eaa'
fig=plt.figure(figsize=(15,9),facecolor='#081622')
ax=fig.add_axes([.05,.51,.90,.325],facecolor='#102637')
ax.set_aspect('equal')
ax.set_xlim(-299,-157);ax.set_ylim(547,501)
ax.set_xticks(range(-292,-159,16));ax.set_yticks(range(504,545,8))
ax.tick_params(colors=sub,labelsize=11)
for s in ax.spines.values():s.set_visible(False)
def rect(x,y,w,d,color,alpha=1):
    ax.add_patch(Rectangle((y-d/2,x-w/2),d,w,facecolor=color,alpha=alpha,edgecolor='#0f2033',lw=1))
for x,y,z in frame['slab']:rect(x,y,8,8,grey,.33)
for p in frame['pads']:
    x,y,z=p['center']
    ax.scatter(y,x,s=9,color=grey)
for i,m in enumerate(issue['machines']):
    x,y,z=m['at'];color=gold if i<4 else green
    tag='RF-'+str(101+i)
    rect(x,y,20,10,color)
    ax.text(y,x,tag,rotation=90,color='#091727',ha='center',va='center',weight='bold',size=11)
    box('PLASTIC' if i<4 else 'RESIDUE',m['at'],20,10,tag)
for i,c in enumerate(issue['tanks']):
    x,y,z=c
    rect(x,y,4,4,green if i else blue)
    box('FUEL' if i else 'CRUDE',c,4,4,'T'+str(i+1))
box('STORAGE',[532.5,-201.5,136],11,5,'ST-102')
rect(532.5,-201.5,11,5,'#dba6ec')
for row in read('process-ports'):
    for p in row['ports'].values():
        tag=next(k for k,v in rec['networksAtTest'].items() if v==p['net'])
        model.add_circle(xyz([p[k]/100 for k in 'xyz']),.27,dxfattribs={'layer':tag.upper()})
ax.annotate('Crude inlet',xy=(-212,538),xytext=(-226,544),size=12,color=blue,arrowprops={'color':blue,'arrowstyle':'->'})
ax.annotate('Fuel storage',xy=(-189,533),xytext=(-193,520),color=green,size=12,arrowprops={'color':green,'arrowstyle':'->'})
ax.annotate('Plastic dispatch',xy=(-201.5,526),xytext=(-216,512),color='#efc5fc',size=12,arrowprops={'color':'#efc5fc','arrowstyle':'->'})
def text(x,y,s,c=ink,n=15,b=False):
    fig.text(x,y,s,size=n,color=c,weight='bold' if b else 'normal')
text(.05,.93,'O2    /    NORTH POLYMER WORKS',ink,26,True)
text(.05,.876,'02     LINE A     /     INSTALLED EQUIPMENT',green,14,True)
text(.704,.928,'O2-A    /    LINE IN SERVICE',gold,15,True)
text(.704,.876,'NORTH   ←       GAME Y  →      X  ↓',sub,13)
for x,h,t,a,b in [(.05,'01    STRUCTURE','136 × 40 m','27 concrete footings','61 steel members  /  85 slabs'),
                  (.37,'02    PROCESS','4 + 1 refineries','80 plastic/min design','26.67 m³/min residual fuel'),
                  (.68,'03    CONNECTIONS','3 fluid networks','Crude inlet at X 538','Y −212 m    /    Z 137.75 m')]:
    text(x,.397,h,green,14,True);text(x,.333,t,ink,21,True)
    text(x,.275,a,sub);text(x,.231,b,sub)
text(.05,.144,'Line A     120 m³/min crude    •    80 plastic/min to ST-102    •    26.67 m³/min fuel for G4',gold,15)
text(.05,.061,'266 installed components     /     Deck +136 m     /     '+rec['save']+'     /     SHA-256   '+rec['hash'][:16],sub,12)
fig.savefig(root/'site-cad/O2-plant.png',dpi=120)
model.add_text('O2-A  |  +136 m  |  ENU m  |  Isolated G4 circuit  |  Oil main connected  |  ST-102 to R2 + R3',height=1.3).set_placement((503,300))
doc.set_modelspace_vport(height=155,center=(525,228))
doc.saveas(root/'site-cad/O2-plant.dxf')
assert not ezdxf.readfile(root/'site-cad/O2-plant.dxf').audit().errors
