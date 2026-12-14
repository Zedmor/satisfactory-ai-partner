"""C7 installation drawing with true positions of support members and equipment."""
import json
from pathlib import Path
import ezdxf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

root=Path(__file__).resolve().parents[1]/"planner/runs/c7-cubes"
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
plan=plot([.075,.565,.56,.305],(1384,1449),(115,77))
elev=plot([.075,.122,.56,.295],(1384,1449),(125,181))
plan.set_ylabel("Y south  /  m")
elev.set_ylabel("Elevation  /  m")
elev.set_xlabel("X east  /  m")
lines([(1388,80,176),(1444,80,176),(1444,112,176),(1388,112,176),(1388,80,176)],'DECK')
plan.add_patch(Rectangle((1388,80),56,32,fc='#e1efee',ec=green))
for k in ['West','East','Hall']:
    kit=read(k)
    r=read('placed-'+k)
    assert r['stamp']==kit['name'] and r['charged']==kit['cost']
    for v in kit['members']:
        a,b=v['p'],v['q']
        ms.add_line(point(a),point(b),dxfattribs={'layer':'STEEL'})
        elev.plot([a[0],b[0]],[a[2],b[2]],color=rust if v['role']=='truss' else slate,lw=1.3)
    for pad in kit['pads']:
        x,y,z=pad['center']
        plan.scatter(x,y,s=24,c=slate,zorder=4)
        elev.add_patch(Rectangle((x-2,z),4,2,fc=slate))
        ms.add_point(point((x,y,z)),dxfattribs={'layer':'FOOT'})
elev.plot([1388,1444],[175,175],lw=4,c=green)
elev.text(1420,154,'32 m clear span',weight='bold',color=rust,ha='center')
elev.text(1420,143,'Keep ground access open',color=slate,ha='center')
for x,y,w,h,t in [(1401.5,94.5,10,15,'AS-101'),(1413,92.5,5,10,'101'),(1420,92.5,5,10,'102'),(1431.5,92.5,5,10,'103')]:
    plan.add_patch(Rectangle((x-w/2,y-h/2),w,h,fc='white',ec=green))
    lines([(x+i*w/2,y+j*h/2,176)for i,j in [(-1,-1),(1,-1),(1,1),(-1,1),(-1,-1)]],'EQUIPMENT')
    tag(x,y+1,176,t)
wire=[[v[k]/100 for k in 'xyz'] for v in read("power")['sockets']]
lines(wire,'CABLE')
plan.plot(*zip(*(v[:2]for v in wire)),color=blue)
tag(1437,105,183,'C6 power',blue)
title(.063,.975,'C7    /    Pressure Conversion Cubes',ink,23)
title(.075,.91,'01    PLAN     •     FLOOR +176 m',green,13)
title(.075,.468,'02    SOUTH ELEVATION     •     SUPPORTS AND TRUSSES',green,13)
title(.67,.885,'Assembly sequence',green,16)
title(.67,.822,'West R4    ·    60 parts\nEast R3    ·    57 parts\nHall R4    ·    234 parts\nC6 feeder    ·    2 Cable')
title(.67,.642,'Production',green,16)
title(.67,.582,'ST-101    Fused Modular Frames\nST-102    Radio Control Units\nAS-101    25% clock\nST-103    Dispatch to accelerator')
title(.67,.41,'One cube every four minutes\nTrial order    20 frames and 40 radio units')
title(.67,.29,'Field work',green,16)
title(.67,.23,'Clear the canopy and install stairs.\nKeep the ground route away from the\ncreature nest. Check the support joints\nbefore opening pedestrian access.')
doc.saveas(root/'site-cad/C7-field.dxf')
fig.savefig(root/'site-cad/C7-field.png',dpi=145)
