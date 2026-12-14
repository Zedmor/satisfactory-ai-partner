"""Plot both propulsion halls from paid installation receipts in world metres."""
import json
from pathlib import Path
import ezdxf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

root = Path(__file__).resolve().parents[1] / 'planner/runs/t1-propulsion'
def read(key):
    return json.loads((root / (key+'.json')).read_text())

doc = ezdxf.new("R2010", setup=True)
doc.units = 6
ms = doc.modelspace()
for layer, index in [('DECK',3), ('STEEL',9), ('FEEDER',5), ('EQUIPMENT',30), ('NOTES',7)]:
    doc.layers.add(layer, color=index)

def xyz(p):
    return (p[0], -p[1], p[2])

def poly(pts, layer):
    ms.add_polyline3d([xyz(p) for p in pts], dxfattribs={'layer':layer})

fig = plt.figure(figsize=(15,9), facecolor='#f6f9fb')
ink,green,gray,orange,blue='#102d40','#006b61','#476678','#b74a10','#2056a3'
ax = fig.add_axes([.05,.105,.535,.74])
ax.set(xlim=(658,775),ylim=(848,718),xlabel='World X  /  east, m',ylabel='World Y  /  south, m')
ax.set_aspect('equal')
ax.set_axisbelow(True)
ax.spines[:].set_color('#b1c3cc')
ax.grid(color='#dce6eb',lw=.7)

def box(x,y,w,d,z,layer,fill,stroke):
    poly([(x,y,z),(x+w,y,z),(x+w,y+d,z),(x,y+d,z),(x,y,z)],layer)
    ax.add_patch(Rectangle((x,y),w,d,fc=fill,ec=stroke,lw=1.2))

def label(x,y,z,t,c=ink,size=10):
    ms.add_text(t,height=1.2,dxfattribs={'layer':'NOTES'}).set_placement(xyz([x,y,z]))
    ax.text(x,y,t,color=c,weight='bold',fontsize=size,ha='center',va='center')

def text(x,y,t,c=ink,size=12):
    fig.text(x,y,t,color=c,size=size,weight='bold' if size>12 else 'normal',va='top')

tower=[668,792.006953125,139.97706054688]
for key,name,product in [('','T1','TURBO MOTORS'),('t2/','T2','ROCKETS')]:
    w=read('commission/'+key+'works')
    stamp=read('commission/'+key+'asbuilt')['stamps'][0]
    assert stamp['name']==w['name'] and stamp['sockets']==80 and stamp['wires']==10
    assert sum(stamp['counts'].values())==w['entities'] and stamp['feeder']
    cx,cy,_=w['modelOrigin']
    assert cx==728 and cy==(750 if key else 816)
    box(cx-40,cy-24,80,48,160,'DECK','#e3f0ef',green)
    for v in w['members']:
        ms.add_line(xyz(v['p']),xyz(v['q']),dxfattribs={'layer':'STEEL'})
    for v in w['pads']:
        x,y,z=v['center']
        ms.add_point(xyz((x,y,z)),dxfattribs={'layer':'STEEL'})
        ax.scatter(x,y,s=18,color=gray)
    for r in w['roots']:
        x,y,z=r['xyz']
        if r['kind']=='Build_ManufacturerMk1_C':
            box(x-9,y-11,18,22,z,'EQUIPMENT','#fce3cb',orange)
            label(x,y,z,'MN-101',orange,9)
    bins=[r['xyz'] for r in w['roots'] if 'StorageContainerMk2' in r['kind']]
    assert len(bins)==5
    for i,(x,y,z) in enumerate(sorted(bins)):
        box(x-2.5,y-5,5,10,z,'EQUIPMENT','#ffffff',green)
        label(x,cy+2,z,str(101+i),green,8)
    label(cx+12,cy+12,160,name+'    '+product,green,11)
    port=w['service'][:2]+[w['service'][2]+7]
    poly([tower,port],'FEEDER')
    ax.plot([tower[0],port[0]],[tower[1],port[1]],'o-',color=blue,lw=1.8,ms=5)

label(669,797,140,'Grid 3',blue)
label(730,783,160,'18 m between decks',gray)
text(.055,.965,'PHASE 4     /     NORTH PROPULSION WORKS                                   INSTALLED     •     02',green,13)
text(.055,.92,'Motor and rocket halls',ink,25)
text(.59,.827,'01    /    T1     •     Turbo Motors',green,16)
text(.59,.77,'32% clock    ·    0.6 motors/min\nFirst 50 to the HUB, then 10 for the accelerator.\nReserve another 250 for rocket production.',gray)
text(.59,.633,'02    /    T2     •     Thermal Propulsion Rockets',green,15)
text(.59,.58,'60% clock    ·    2 rockets per cycle    ·    125 cycles\nDeliver 250 rockets from ST-105 to the elevator.',gray)
text(.59,.48,'Dock              Input                                    Order',ink,13)
for i,(name,n) in enumerate([('Cooling Systems',750),('Fused Modular Frames',250),('Modular Engines',625),('Turbo Motors',250)]):
    y=.432-i*.043
    text(.59,y,'ST-'+str(101+i),green)
    text(.683,y,name)
    text(.897,y,str(n))
text(.59,.235,'03    /    Field notes',green,15)
text(.59,.183,'T2 is 2 m north of the original layout, at +160 m.\nBoth halls have independent feeders to the west tower.\nKeep ground hazards clear of personnel. Add stairs,\nclear foliage and fit glazing before final handover.',gray)
out=root/'site-cad'
doc.saveas(out/'Propulsion.dxf')
fig.savefig(out/'Propulsion.png',dpi=145)
