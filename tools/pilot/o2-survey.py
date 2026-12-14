"""Build the O2 source survey from the same save geometry as the local viewer."""
from pathlib import Path
import json
import math
import ezdxf
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.ticker import MultipleLocator

tools = Path(__file__).resolve().parents[1]
out = tools/'planner/runs/r2/site-cad'
world = json.loads((tools/'viewer/runs/test/world.json').read_text())
assert world['meta']['session'] == 'test'
nodes = {v['id']:v for v in world['nodes']}
ink, blue, teal, grey, gold = '#edf3fb','#64bcff','#64e4c5','#9aaec1','#ffc674'
doc = ezdxf.new('R2018',setup=True)
doc.units = 6
model = doc.modelspace()
fig = plt.figure(figsize=(16,10),facecolor='#101a25')
ax = fig.add_axes([.036,.14,.48,.706], facecolor='#142433')
ax.set(xlim=(465,572),ylim=(-13,-117))
ax.set_aspect("equal")
ax.grid(color='#263b50',lw=.6)
for axis in (ax.xaxis,ax.yaxis):
    axis.set_major_locator(MultipleLocator(10))
ax.tick_params(colors=grey,length=0,labelsize=10)
for spine in ax.spines.values():
    spine.set_visible(False)

def text(x,y,msg,size=12,color=ink,bold=False):
    fig.text(x,y,msg,color=color,fontsize=size,weight='bold' if bold else 'normal')

text(.047,.939,'HAMBURG    /    O2B     +     R3                                    SUPPLY STUDY     02',12,teal,True)
text(.047,.883,'Node 459    /    Hypertube crossing',29,ink,True)
text(.741,.90,'HOLD    /    ROUTE CHECK',13,gold,True)
for layer,title,col,idx in [('pipes','Pipes',blue,5),('hyper','Hypertubes',teal,4),('power','Power spans',gold,2)]:
    doc.layers.add(layer,color=idx)
    lines = world['lines'][layer]
    assert len(lines)%6==0
    segments=[]
    for i in range(0,len(lines),6):
        a,b=lines[i:i+3],lines[i+3:i+6]
        if min(a[0],b[0])>572 or max(a[0],b[0])<465 or min(a[1],b[1])> -13 or max(a[1],b[1])< -117:
            continue
        segments.append([a[:2],b[:2]])
        model.add_line((a[0],-a[1],a[2]),(b[0],-b[1],b[2]),dxfattribs={'layer':layer})
    ax.add_collection(LineCollection(segments,colors=col,linewidths=1.6,label=title))
doc.layers.add('SOURCE',color=7)
for name,no,tx,ty in [('B   459',459,534,-111),('A   458',458,508,-37)]:
    node=nodes['BP_ResourceNode'+str(no)]
    assert node['used']==(no==458) and node['purity']=='normal'
    x,y,z=node['at']
    txt=f"{name}   /   {node['purity'].upper()}\n{x:g}, {y:g}, {z:g}"
    col=teal if no==458 else ink
    ax.scatter(x,y,s=150,c=col,edgecolor='#101a25',linewidth=2,zorder=6)
    ax.annotate(txt,(x,y),xytext=(tx,ty),color=col,fontsize=11,weight='bold',linespacing=1.45,
                arrowprops={'arrowstyle':'-','color':col,'shrinkA':6,'shrinkB':9})
    model.add_circle((x,-y,z),2,dxfattribs={'layer':'SOURCE'})
    model.add_text(txt.replace('\n','   '),height=2,dxfattribs={'layer':'SOURCE'}).set_placement((x+4,-y,z))
study=json.loads((tools/'planner/runs/o2/commission/design/o2b-study.json').read_text())
route=study['points']
assert len(route)==13 and all(not r['hit'] for r in study['hits'][1:-1])
assert min(study['groundUpperM'])>131
target=nodes['BP_ResourceNode459']['at']
def separation(a,b):
    d=[j-i for i,j in zip(a,b)]
    t=max(0,min(1,sum((u-v)*k for u,v,k in zip(target[:2],a,d))/(d[0]**2+d[1]**2 or 1)))
    hit=[v+w*t for v,w in zip(a,d)]
    return math.dist(hit[:2],target[:2]),hit[2]-target[2]
tube=world['lines']['hyper']
raw=[(tube[i:i+3],tube[i+3:i+6]) for i in range(0,len(tube),6)]
gap,dz=min(separation(a,b) for a,b in raw)
assert gap<1 and 0<dz<2
preview=json.loads((tools/'planner/runs/o2/commission/design/o2b-stocked-preview.json').read_text())['holo']
assert preview['ok'] and preview['yaw']==0 and not preview['reasons']
assert math.dist(target,[preview['loc'][k]/100 for k in 'xyz'])<.2
assert all(any(math.dist(pt,a)<.2 for ab in raw for a in ab) for pt in [route[0],route[-1]])
trial=min(separation(a,b)[0] for a,b in zip(route,route[1:]))
assert trial>9
length=sum(math.dist(a,b) for a,b in zip(route,route[1:]))
doc.layers.add('DETOUR_STUDY',color=3)
model.add_polyline3d([(x,-y,z)for x,y,z in route],dxfattribs={'layer':'DETOUR_STUDY'})
model.add_text('PROPOSED ONLY - CHECK BENDS AND ENTRY',height=1.25,dxfattribs={'layer':'DETOUR_STUDY'}).set_placement((518,67,139))
ax.plot(*zip(*(pt[:2] for pt in route)),color='#acfa73',lw=2,ls='--',marker='.',ms=5,label='Detour study')
ax.annotate('Trial only',route[6][:2],xytext=(544,-68),color='#acfa73',fontsize=10,weight='bold',arrowprops={'arrowstyle':'-','color':'#acfa73'})
ax.annotate('Entry',route[-1][:2],xytext=(512,-61),color=ink,fontsize=10,arrowprops={'arrowstyle':'-','color':ink})
ax.add_patch(plt.Circle(target[:2],4,fc='none',ec=gold,lw=1.5))
ax.legend(loc='lower right',frameon=False,labelcolor=ink,fontsize=10,ncol=2)
text(.05,.087,'World metres     /     North up     /     X east, Y south     /     DXF uses north-positive Y',10,grey)
text(.05,.052,'Save    '+world['meta']['saved']+'      •      Dashes show a possible route. Existing tube remains in use.',10,grey)
x=.55
text(x,.81,'01     Keep the existing line running',17,blue,True)
text(x,.761,'A uses node 458 for 120 m³/min of crude oil.',12)
text(x,.725,'80 plastic/min leaves a 56/min gap for R2 + R3.',12)
text(x,.689,'B needs the unused normal node 459.',12)
text(x,.614,'02     Check the crossing before placement',17,blue,True)
text(x,.565,f'Tube centreline passes {gap:.1f} m from the node in plan',12)
text(x,.529,f'and {dz:.1f} m above it. Yaw 0° preview passed despite overlap.',12,gold)
text(x,.487,f'Trial length {length:.1f} m   /   nearest approach {trial:.1f} m in plan.',12)
text(x,.451,'11 interior samples clear at 1.05 m radius.',12)
text(x,.415,'Verify supports, curves, both ends and passenger travel.',11,grey)
text(x,.341,'03     R3 supply per factory minute',17,blue,True)
text(x,.292,'B uses 120 m³ crude for 80 plastic and 40 m³ residue.',12)
text(x,.256,'Residual fuel needs a continuous 26.67 m³/min outlet.',12,gold)
text(x,.220,'Check startup power separately from G4.',12,grey)
text(x,.157,'80 plastic + 40 copper sheets → 20 boards',15,teal,True)
text(x,.107,'Allow 50.65 MW on circuit 3 for R3. Verify sheet surplus.',11)
text(x,.065,'B is unbuilt. Existing 35 m tube, ID 2147208751, remains in service.',10,grey)
assert not doc.audit().errors
doc.saveas(out/'O2-survey.dxf')
fig.savefig(out/'O2-survey.png',dpi=135)
print('XY, vertical, proposed XY, length',gap,dz,trial,length)
