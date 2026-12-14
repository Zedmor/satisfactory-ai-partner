"""C8 accelerator drawing with true positions of support members and equipment."""
import json
from pathlib import Path
import ezdxf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

root=Path(__file__).resolve().parents[1]/"planner/runs/c8-accelerator"
def read(name):
    return json.loads((root/("commission/"+name+".json")).read_text())

fig=plt.figure(figsize=(14,8),facecolor="#f6f9fb")
doc=ezdxf.new('R2010',setup=True)
doc.units=6
ms=doc.modelspace()
for k,c in [('STEEL',9),('FOOT',8),('DECK',3),('EQUIPMENT',30),('CABLE',5),('NOTES',8)]:
    doc.layers.add(k,color=c)
ink,green,rust,blue,slate="#102d40","#006b61","#b74a10","#2455ad","#46677c"
def point(p):
    x,y,z=p
    return (x,-y,z)
def lines(pts,layer):
    ms.add_polyline3d([point(p)for p in pts],dxfattribs={'layer':layer})
def plot(rect,x,y):
    a=fig.add_axes(rect)
    a.set(xlim=x,ylim=y)
    a.set_axisbelow(True)
    a.grid(color='#dce6eb')
    a.spines[:].set_color('#b1c3cc')
    a.tick_params(labelsize=9)
    return a
def title(x,y,s,c=ink,n=12):
    fig.text(x,y,s,color=c,fontsize=n,weight="bold"if n>12 else "normal",va="top")
def tag(x,y,z,t,c=green):
    plan.text(x,y,t,ha='center',color=c,size=10,weight='bold')
    ms.add_text(t,height=1,dxfattribs={'layer':'NOTES'}).set_placement(point((x,y,z)))
plan=plot([.074,.12,.40,.74],(1372,1485),(186,49))
plan.set(xlabel="X east  /  m",ylabel="Y south  /  m",aspect="equal")
elev=plot([.566,.535,.382,.328],(1376,1456),(100,215))
elev.set(ylabel="Elevation  /  m",xlabel="X east  /  m")
def box(x,y,w,h,z,d,t,col):
    plan.add_patch(Rectangle((x,y),w,h,fc=col,ec=green))
    corners=[(x,y),(x+w,y),(x+w,y+h),(x,y+h),(x,y)]
    for k in [z,z+d]:
        lines([(a,b,k) for a,b in corners],'EQUIPMENT')
    for a,b in corners[:-1]:
        lines([(a,b,z),(a,b,z+d)],'EQUIPMENT')
    if t:
        tag(x+w/2,y+h/2+1,z,t)
for key in ['Bents','Deck','Feed','Dispatch']:
    m=read(key)
    assert read('placed-'+key)['charged']==m['cost']
    for a in m['members']:
        p,q=a['p'],a['q']
        lines([p,q],'STEEL')
        if key in ['Bents','Deck']:
            elev.plot([p[0],q[0]],[p[2],q[2]],lw=1,color=rust if a['role']=='web' else slate)
    for pad in m['pads']:
        x,y,z=pad['center']
        elev.add_patch(Rectangle((x-2,z),4,2,fc=slate))
        ms.add_point(point((x,y,z)),dxfattribs={'layer':'FOOT'})
    for r in m['roots']:
        x,y,z=r['xyz']
        if r['kind'].startswith('Build_Foundation'):
            box(x-4,y-4,8,8,z-.5,1,'','#e5f3f0')
box(1398,134,37,27,176,32.27,'PA-101','white')
box(1427.5,162.5,5,11,176,8,'','white')
box(1429,87,5,11,176,8,'','white')
box(1468,49,5,11,176,8,'','white')
tag(1455,55,176,'C6  Powder')
tag(1416,93,176,'C7  Cubes')
tag(1409,173,176,'Pasta dispatch')
elev.add_patch(Rectangle((1398,176),37,32.27,fc='white',ec=rust))
elev.text(1416.5,191,'Accelerator\nenvelope',color=rust,ha='center',weight='bold')
elev.plot([1380,1452],[175.5]*2,color=green,lw=3)
axis=read('axis')
for key,c in [('power',blue),('branch',blue)]:
    pts=[[v[k]/100 for k in 'xyz'] for v in read(key)['sockets']]
    lines(pts,'CABLE')
    plan.plot(*zip(*(v[:2]for v in pts)),color=c,lw=1.6,marker='o',ms=4)
ms.doc.layers.add('BELT',color=30)
for key in ['feed','dispatch']:
    prev=None
    for p in axis[key]:
        if prev and sum((x-y)**2 for x,y in zip(p,prev))<6:
            lines([prev,p],'BELT')
            plan.plot([prev[0],p[0]],[prev[1],p[1]],lw=2.3,c=rust)
        prev=p
title(.06,.97,'C8    /    Nuclear Pasta',ink,24)
title(.075,.91,'01    PLAN    •    CONVEYORS AND POWER',green,13)
title(.563,.91,'02    SOUTH ELEVATION    •    +176 m DECK',green,13)
title(.565,.419,'03    PROCESS AND SUPPLY',green,13)
title(.565,.369,'C6   Copper Powder     115.3 m    /    200 per cycle\nC7   Pressure Cubes      41.1 m    /    1 per cycle\nC8   Nuclear Pasta           4.9 m    /    1 per cycle',rust)
title(.565,.245,'Circuit 3    /    C7 feeder and accelerator branch',blue)
title(.565,.195,'Eight footings support a 72 × 40 m deck.\nThe accelerator outline uses the measured bounds.\nClear foliage and verify walking access before use.')
title(.075,.045,'Field issue   /   Installed geometry     •     Metres     •     DXF Y points north',slate,10)
(root/'site-cad').mkdir(exist_ok=True)
doc.saveas(root/'site-cad/C8-field.dxf')
fig.savefig(root/'site-cad/C8-field.png',dpi=145)
