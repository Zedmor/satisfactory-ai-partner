"""L-03 mileage plan, long section and delivery detail with world-space DXF."""
import math
import json
from pathlib import Path

import ezdxf
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle

root=Path(__file__).resolve().parents[1]/'planner/runs/p1'
out=root/'site-cad'
def schedule(file):
    return json.loads((root/file).read_text())
b=schedule('bx.json')
saved=schedule('../l2-live/p1-installed.json')
record=next(s for s in saved['stamps'] if s['name']==b['name'])
assert b['cost']==record['cost'] and record['objects']==b['entities']
assert saved['bauxite']['path'][-1]=='Build_OilRefinery_C_2147319993'
links=schedule('masterplan.json')['links']
ore=next(l for l in links if l['id']=='L-03')
line=ore['points'][:-1]
assert line[0]==b['start'] and line[-1]==b['runs'][-1]['to']
d=[0]
for a,c in zip(line,line[1:]):d.append(d[-1]+math.dist(a,c))
assert abs(d[-1]-b['length'])<.12
navy,blue,slate,pale,warm,wet='#153248','#126581','#527287','#eaf0f4','#c85912','#007f74'
doc=ezdxf.new('R2018',setup=True)
doc.units=6
space=doc.modelspace()
for layer,color in [('MK3',30),('PIER',8),('BEAM',9),('BX-NOTE',7),('MERGER',5),('WATER',4)]:
    doc.layers.add(layer,color=color)
def world(p):return p[0],-p[1],p[2]
def route(pts,layer):space.add_polyline3d([world(p) for p in pts],dxfattribs={'layer':layer})
def note(p,txt):space.add_text(txt,height=.9,dxfattribs={'layer':'BX-NOTE'}).set_placement(world(p))
def square(center,r,layer):
    x,y,z=center
    route([(x+a*r,y+c*r,z) for a,c in [(-1,-1),(-1,1),(1,1),(1,-1),(-1,-1)]],layer)
route(line,'MK3')
square(b['merger'],1,'MERGER')
note(b['start'],'BX / north outlet')
note(b['end'],'P1 / Mk.2 input')
for m in b['members']:route([m['p'],m['q']],'BEAM')
water=[(1236,511,133.75),(1236,524,133.75),(1248.5,524,133.75)]
route(water,'WATER')
plt.rcParams.update({'text.color':navy,'axes.labelcolor':slate,'xtick.color':slate,'ytick.color':slate})
fig=plt.figure(figsize=(16,10),facecolor='#f7fafb')
plan=fig.add_axes([.068,.505,.896,.356])
profile=fig.add_axes([.068,.143,.587,.24])
detail=fig.add_axes([.71,.143,.252,.24])
for ax in [plan,profile,detail]:
    ax.set_axisbelow(True)
    ax.grid(color=pale,lw=.8)
    for bar in ax.spines.values():bar.set_color('#cedde4')
plan.set(xlim=(976,1260),ylim=(572,490),ylabel='Y south   /   m')
plan.set_aspect('equal')
plan.xaxis.tick_top()
plan.text(1012,501,'BX   /   2,400 ore buffer',weight='bold',color=blue,fontsize=13)
plan.annotate('',(997,501),(1011,501),arrowprops=dict(arrowstyle='->',color=blue))
plan.text(1012,510,'Outlet  996.91, 501.10     •     Z 115.91',color=slate)
plan.text(1218,505,'P1   /   WEST INLET',weight='bold',color=blue,ha='right',fontsize=13)
plan.text(1218,514,'1248.50, 522.00     •     Z 137.00',ha='right',color=slate)
plan.annotate('',(1247,522),(1220,506),arrowprops=dict(arrowstyle='->',color=blue))
plan.plot(*zip(*(p[:2] for p in line)),color=warm,lw=3,zorder=4)
plan.scatter(*b['start'][:2],s=85,color=blue,zorder=5)
plan.scatter(*b['merger'][:2],s=85,color=blue,zorder=5)
plan.text(1112,535,'SOUTH VIADUCT    /    Y 562    /    Z 137',ha='center',color=blue,weight='bold',fontsize=14)
plan.text(1112,545,'Typical span 28 m     •     West to east     •     Passes below the L2 tracks',ha='center',color=slate,fontsize=11)
for x in (1040,1100,1150,1200):
    plan.annotate('',(x+5,562),(x,562),arrowprops=dict(arrowstyle='-|>',color=warm,lw=2,mutation_scale=20),zorder=6)
profile.set(xlim=(-6,376),ylim=(92,145),xlabel='Distance along conveyor   /   m',ylabel='Z   /   m')
profile.plot(d,[p[2] for p in line],lw=3,color=warm,zorder=5)
def station(pad):
    x,y,_=pad['center']
    return min(range(len(line)), key=lambda i:math.dist((x,y),line[i][:2]))
for j,pad in enumerate(sorted(b['pads'],key=station)):
    x,y,z=pad['center']
    r=1 if pad['small'] else 4
    square(pad['center'],r,'PIER')
    ref=f'B{j+1:02}'
    note((x+1,y-2,z),ref)
    plan.add_patch(Rectangle((x-r,y-r),2*r,2*r,facecolor='#b7ceda',edgecolor=blue,lw=1))
    if y==562 and x>1000:plan.text(x,y-7,ref,color=blue,ha='center',size=9)
    i=station(pad)
    profile.plot([d[i],d[i]],[pad['ground'],line[i][2]],lw=2.5,color=slate)
    profile.plot([d[i]-r,d[i]+r],[pad['ground']]*2,color=navy,lw=3)
profile.text(90,119,'21.09 m rise   /   23.7° maximum incline',weight='bold',color=blue,bbox=dict(facecolor='white',edgecolor='none'))
profile.text(90,111,'Footing markers show surveyed ground at each pier.',color=slate,bbox=dict(facecolor='white',edgecolor='none'))
detail.set(xlim=(1224,1253),ylim=(529,512))
detail.set_aspect('equal')
detail.plot(*zip(*(p[:2] for p in water)),color=wet,lw=4)
detail.plot(*zip(*(p[:2] for p in line if p[0]>=1224)),color=warm,lw=3)
detail.add_patch(Rectangle((1246.5,521),2,2,facecolor=blue))
detail.text(1229.5,515,'Water below BX',weight='bold',color=wet)
detail.text(1229.5,517.8,'3.25 m between axes',color=wet)
detail.annotate('',(1236,522),(1238,518),arrowprops=dict(arrowstyle='->',color=wet))
detail.text(1246,527.2,'Mk.2    120/min',color=blue,weight='bold',ha='center')
fig.text(.068,.939,'P1    /    Bauxite conveyor',size=24,weight='bold')
fig.text(.068,.9,'TITAN FOREST     /     L-03     /     FIELD DRAWING    04              •              World metres     /     North up     /     X east',color=slate,size=11)
fig.text(.96,.938,'369.8 m    /    13 Mk.3 sections',size=17,weight='bold',ha='right',color=warm)
fig.text(.96,.9,'16 supports     /     1 merger     /     112 installed pieces',ha='right',color=slate,size=11)
fig.text(.068,.415,'01    /    Long section',weight='bold',size=15)
fig.text(.71,.415,'02    /    Hall connection',weight='bold',size=15)
fig.text(.068,.038,'Installed    •    393 steel beams     /     80 concrete     /     2 iron plates     /     2 iron rods',weight='bold',color=blue,size=12)
fig.text(.96,.038,'270/min trunk     •     120/min at the hall',ha='right',size=12,weight='bold',color=warm)
doc.saveas(out/'P1-bauxite.dxf')
audit=ezdxf.readfile(out/'P1-bauxite.dxf').audit()
assert not audit.errors and not audit.fixes
fig.savefig(out/'P1-bauxite.png',dpi=150)
