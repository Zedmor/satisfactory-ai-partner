"""As-built W1 field sheet. DXF axes east and north, game axes east and south."""
import json
from pathlib import Path

import ezdxf
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle

root = Path(__file__).resolve().parents[1] / 'planner/runs/w1'
out = root / 'site-cad'
out.mkdir(exist_ok=True)


def read(name):
    return json.loads((root / 'commission' / (name + '.json')).read_bytes())


def cad_point(p):
    x, y, z = p
    return x, -y, z


def path(layer, points):
    model.add_polyline3d(list(map(cad_point, points)), dxfattribs={'layer': layer})


def symbol(layer, pos, name):
    x, y, z = cad_point(pos)
    model.add_circle((x, y, z), 1.5, dxfattribs={'layer': layer})
    model.add_text(name, height=1.1, dxfattribs={'layer': layer}).set_placement((x+2, y, z))


doc = ezdxf.new('R2010', setup=True)
doc.units = 6
model = doc.modelspace()
for layer, color in [('HALL', 7), ('PLANT', 3), ('POWER', 2), ('ORE', 4), ('FOOTINGS', 8), ('FRAME', 9)]:
    doc.layers.add(layer, color=color)

data, hall, feed, grid, frame = map(read, ['w1-asbuilt', 'hall', 'feed', 'grid', 'frame'])
assert len(data['machines']) == 19 and len(hall['bins']) == 3
fig = plt.figure(figsize=(16, 10), facecolor='#0b1825')
fg, dim, teal, ochre, blue = '#eff6fa', '#adc3d4', '#58e1bf', '#ffbd62', '#69bffd'


def label(x, y, s, size=12, color=fg, bold=False):
    fig.text(x, y, s, fontsize=size, color=color, weight='bold' if bold else 'normal')


def axes(rect, yrange, ylabel, xmax=148):
    a = fig.add_axes(rect, facecolor='#102334')
    a.set(xlim=(-116, xmax), ylim=yrange, axisbelow=True)
    a.set_ylabel(ylabel, color=dim)
    a.grid(color='#253947')
    a.tick_params(colors=dim)
    for edge in a.spines.values():
        edge.set_visible(False)
    return a


label(.06,.939,'W1    /    Eastern copper and wiring',25,fg,True)
label(.718,.947,'FIELD ISSUE     •     '+data['saved'][:16].replace('T',' ')+' UTC',11,teal,True)
label(.06,.898,'HAMBURG     /     240 × 40 m     /     Floor Z 168 m     /     Game Y increases southwards     /     ← North',13,dim)
a = axes([.065,.52,.88,.34], (1498,1598),'East  ·  X (m)')
a.set_aspect('equal', adjustable='box')
a.add_patch(Rectangle((-104,1544),240,40,edgecolor=fg,facecolor='#20394b'))
footprint = [[1544,-104,168],[1584,-104,168],[1584,136,168],[1544,136,168]]
path('HALL', footprint + footprint[:1])
for part in [grid, feed, frame]:
    for m in part['members']:
        path('FRAME',[m['p'],m['q']])
    for p in part['pads']:
        x,y,z=p['center']
        path('FOOTINGS',[[x+i,y+j,z] for i,j in [(-1,-1),(-1,1),(1,1),(1,-1),(-1,-1)]])
        a.scatter(y,x,s=14,c='#92a6b7',marker='s')

for i, m in enumerate(sorted(data['machines'],key=lambda r:r['at'][1])):
    x,y,z=m['at']
    symbol('PLANT',m['at'],str(i+1)+' '+m['recipe'][7:-2])
    a.scatter(y,x,s=78,c=teal,marker='s')
for lo,hi,s in [(-99,-14,'8   Wire'),(-12,24,'4   Copper'),(26,66,'4   Cable'),(68,81,'Stator'),(83,108,'2   Wiring'),(110,133,'Docks')]:
    a.plot([lo,hi],[1579]*2,color=dim,lw=1)
    a.text((lo+hi)/2,1594,s,ha='center',color=fg,fontsize=10)
symbol('HALL',[1582,-92,168],'ROCK - approximate')
a.scatter(-92,1582,marker='^',s=95,color=ochre,zorder=7)
a.text(-112,1578,'Rock',color=ochre,fontsize=10)
for i, p in enumerate(hall['bins']):
    symbol('PLANT',p,'ST-'+str(101+i))
    a.scatter(p[1],p[0],s=80,c=blue,marker='s',zorder=6)
    a.text(p[1],1564,str(i+101),color=fg,rotation=90,ha='center',va='top',fontsize=10)
a.text(-97,1556,'ST-101   Ore      /      ST-102   Pipe      /      ST-103   Automated Wiring',color=fg,fontsize=12)
line = feed['checked']
path('ORE',line)
a.plot([r[1]for r in line],[r[0]for r in line],color=blue,lw=2)
miner = read('miner')['actor']['xyz']
pos=[miner[k]/100 for k in 'xyz']
symbol('ORE', pos, '513  Copper Mk.2')
a.scatter(pos[1],pos[0],marker='D',color=blue,s=110)
a.text(44,1524,'513   /   Mk.2',ha='right',color=blue,fontsize=12)
a.text(44,1514,f"{feed['length']:.1f} m   •   Mk.3 belt + two lifts",ha='right',color=dim,fontsize=11)
e = read('wire-hall')['end']
poles=grid['poles']
b=axes([.065,.165,.53,.215],(139,172),'Elevation  ·  Z (m)')
c=axes([.665,.165,.28,.215],(1470,1560),'East  ·  X (m)',320)
c.set_xlim(30,320)
for run in [poles,[poles[-2],[e[k]/100 for k in 'xyz']]]:
    path('POWER',run)
    for view in a,c:
        view.plot([p[1]for p in run],[p[0]for p in run],color=ochre,marker='o',ms=4)
for p in poles[1:-1]:
    symbol('POWER',p,'Mast')
c.text(302,1477,'P1',ha='right',color=ochre)
c.text(88,1548,'W1',ha='right',color=ochre)
c.text(46,1516,'513',color=ochre)
for x,color,side in [(1548,blue,'West'),(1580,teal,'East')]:
    values=sorted((p['center'][1],p['ground'])for p in frame['pads'] if p['center'][0]==x)
    assert len(values)==16
    y,z=zip(*values)
    b.plot(y,z,color=color,marker='.',label=side)
    b.vlines(y,z,168,color=color,alpha=.35)
b.hlines(168,-104,136,colors=fg)
b.legend(frameon=False,labelcolor=fg,ncol=2,loc='lower left')
label(.065,.418,'01     /     Frame section at 32 surveyed footings',14,fg,True)
label(.665,.418,'02     /     Circuit 3 feeder',14,fg,True)
label(.065,.098,'Design per minute     •     120 copper ore + 15 steel pipes    →    5 Automated Wiring     /     Pipe and dispatch use Foreman freight.',12,teal)
label(.065,.051,'Rock at NE corner, location approximate. Use west aisle. Stairs and glazing deferred. DXF uses X, −Y, Z in metres. Ground interpolated between pads.',11,dim)
doc.saveas(out/'W1.dxf')
assert not ezdxf.readfile(out/'W1.dxf').audit().has_errors
fig.savefig(out/'W1.png',dpi=145)
