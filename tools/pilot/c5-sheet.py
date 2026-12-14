"""C5 field services drawn from the paid hall, cable and conveyor receipts."""
from pathlib import Path
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import ezdxf

root=Path(__file__).resolve().parents[1]/'planner/runs/c5-sheets'
out=root/'site-cad'
def read(k):return json.loads((root/'commission'/(k+'.json')).read_text())
def xyz(d):return [d[k]/100 for k in 'xyz']
dark,muted,green,cu,blue='#142d3e','#4a6371','#007568','#ba5216','#1857ae'
fig=plt.figure(figsize=(15,9),facecolor='#f4f7f8')
ax=fig.add_axes([.055,.10,.51,.75])
ax.set_aspect('equal')
ax.set(xlim=(1364,1594),ylim=(108,-119),xlabel='World X   /   east, m',ylabel='World Y   /   south, m')
ax.set_xticks(range(1380,1590,40));ax.set_yticks(range(-100,110,20))
ax.grid(color='#dce6eb',lw=.7);ax.set_axisbelow(True)
ax.spines[:].set_color('#a5b7c0')
doc=ezdxf.new('R2010',setup=True);doc.units=6
ms=doc.modelspace()
for k,c in [('POWER',5),('ORE',30),('STRUCTURE',8),('EQUIPMENT',3),('NOTES',7),('CONTEXT',9)]:doc.layers.add(k,color=c)
def pt(p):return (p[0],-p[1],p[2])
def seg(a,b,k):ms.add_line(pt(a),pt(b),dxfattribs={'layer':k})
def label(x,y,z,t):ms.add_text(t,height=1.2,dxfattribs={'layer':'NOTES'}).set_placement((x,-y,z))
def block(x,y,z,w,h,t,active=False):
 color=green if active else muted
 ax.add_patch(Rectangle((x,y),w,h,fc='#daefeb' if active else '#e9eff1',ec=color,lw=1.4))
 ax.text(x+4,y+6,t,color=color,weight='bold',size=10)
 v=[(x,y,z),(x+w,y,z),(x+w,y+h,z),(x,y+h,z)]
 for a,b in zip(v,v[1:]+v[:1]):seg(a,b,'EQUIPMENT' if active else 'CONTEXT')
 label(x+4,y+6,z,t)
block(1384,-96,188,144,32,'C5   /   +188 m',True)
block(1440,-32,188,96,40,'C3   /   +188 m')
block(1544,-56,168,40,176,'W1')
works=read('works');feed=read('feed')
for k in ['works','north','south','feed']:
 data=read(k)
 assert read('placed-'+k)['charged']==data['cost']
 for pad in data['pads']:
  x,y,z=pad['center'];ms.add_circle(pt([x,y,z]),1.85,dxfattribs={'layer':'STRUCTURE'})
  ax.plot(x,y,'.',color=muted,ms=4)
 for m in data['members']:seg(m['p'],m['q'],'STRUCTURE')
 for r in data['roots']:
  if any(s in r['kind'] for s in ['Smelter','Constructor','StorageContainer']):
   ax.scatter(*r['xyz'][:2],marker='s',s=33,c=green)
   ms.add_circle(pt(r['xyz']),2,dxfattribs={'layer':'EQUIPMENT'})
   label(*r['xyz'],r['kind'][6:-2])
for k in ['w1','mine','north','hall']:
 a,b=map(xyz,read('feed-'+k)['sockets']);seg(a,b,'POWER')
 ax.plot([a[0],b[0]],[a[1],b[1]],'o-',color=blue,ms=5,lw=2)
points=feed['line']
for a,b in zip(points,points[1:]):seg(a,b,'ORE')
ax.plot(*list(zip(*points))[:2],color=cu,lw=3)
for r in feed['runs']:
 if r.get('lift'):ax.scatter(*r['from'][:2],s=60,c=cu,zorder=4,edgecolors='white')
mine=xyz(read('mine')['result']['position_cm'])
ax.scatter(*mine[:2],marker='D',s=85,c=cu)
label(*mine,'515   Mk.1')
for x,y,t,c in [(1412,50,'515   /   pure copper',cu),(1431,20,'Lift   +178 m',cu),(1514,-106,'Lift   +189 m',cu),(1400,97,'W1 junction   /   +175 m',blue),(1371,-45,'16 m road reserve',muted),(1450,-7,'Belt below floor',cu)]:
 ax.text(x,y,t,ha='left',va='center',color=c,weight='bold',size=10)
ax.axhspan(-56,-40,facecolor='#cad6dc',alpha=.22)
def text(x,y,t,size=13,c=dark,bold=False):
 fig.text(x,y,t,color=c,fontsize=size,weight='bold' if bold else 'normal',va='top')
text(.052,.959,'C5    /    Eastern copper works',26,dark,True)
text(.055,.896,'FIELD SERVICES     •     NORTH UP     /     WORLD METRES',11,muted,True)
text(.59,.941,'PHASE 4     /     13 DEC 2026     /     REV 1',11,green,True)
for y,n,title,copy,color in [
 (.83,'01','Ore handling','Node 515 feeds ST-101 at 120 ore/min.\nSix Mk.3 belts and two lifts run 201.5 m.\nThe +178 m span passes beneath C3.',cu),
 (.64,'02','Copper conversion','Four smelters supply six constructors.\nDesign output is 60 sheets/min. ST-102\nfeeds HM-1 through the freight worker.',green),
 (.45,'03','Circuit 3','W1 feeds the south mast and miner.\nThe north mast serves the east end of C5.\nAllow 45 MW plus lighting and reserve.',blue),
 (.26,'04','Field limits','Keep the road reserve clear. The west\ncolumn moves inward at the escarpment.\nAccess stairs remain separate work.',muted)]:
 text(.59,y,n+'    '+title,17,color,True);text(.59,y-.049,copy,13)
text(.59,.079,'DXF    /    X east, Y north, Z elevation in metres',10,muted,True)
fig.savefig(out/'C5-services.png',dpi=128)
doc.saveas(out/'C5-services.dxf')
assert not ezdxf.readfile(out/'C5-services.dxf').audit().errors
