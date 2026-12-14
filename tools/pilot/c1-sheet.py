"""Survey drawing from the issued C1 stamp, field and save receipts."""
from pathlib import Path
import json,ezdxf
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
root=Path(__file__).resolve().parents[1]/'planner/runs/c1'
def read(n):return json.loads((root/'commission'/(n+'.json')).read_text())
out=root/'site-cad'
core,feed,proof=map(read,['core','feed','c1-asbuilt'])
assert len(proof['feeders'])==6
doc=ezdxf.new('R2010',setup=True);doc.units=6
cad=doc.modelspace()
fig=plt.figure(figsize=(14,9),facecolor='#0d1925')
ax=fig.add_axes([.032,.08,.52,.84])
ink='#ebf4fd'
def text(x,y,s,size=12,color=ink):
 fig.text(x,y,s,fontsize=size,color=color,family='DejaVu Sans')
def pl(pts,layer,color,w=2):
 if layer not in doc.layers:doc.layers.add(layer,color={'GRID':2,'ORE':4,'DECK':7,'PLANT':3,'STORE':6,'FRAME':8}[layer])
 cad.add_polyline3d([(x,-y,z)for x,y,z in pts],dxfattribs={'layer':layer})
 ax.plot(*zip(*[p[:2]for p in pts]),color=color,lw=w)
def box(x,y,z,w,h,label,layer,c):
 a,b=w/2,h/2
 ax.add_patch(Rectangle((x-a,y-b),w,h,fc=c,alpha=.15))
 pl([(x+i,y+j,z)for i,j in [(-a,-b),(a,-b),(a,b),(-a,b),(-a,-b)]],layer,c,1)
 if label:
  ax.text(x,y,label,color=ink,size=8,ha='center',va='center')
  cad.add_text(label,height=1.15,dxfattribs={'layer':layer}).set_placement((x-a,-y,z))
teal='#46dacc';amber='#ffbb57';blue='#86bcff';green='#abe682'
box(844,-700,144,40,104,'','DECK',blue)
box(796.705,-758.52,122.24,14,16,'439_1','PLANT',green)
for i,(_,pt) in enumerate(core['machines']):box(*pt,10 if i<3 else 15,8 if i<3 else 10,['CN1','CN2','CN3','AS1'][i],'PLANT',green)
for i,pt in enumerate(core['bins']):box(*pt,8,5,str(101+i),'STORE',blue)
for m in feed['members']:pl([m['p'],m['q']],'FRAME','#728baa',.7)
steps=read('stair')['path']
pl([(808,-700,140)]+[t['p'] for t in steps]+[(824,-676,144)],'PLANT',green,3)
ax.text(805,-700,'E1  +140',color=green,ha='right',fontsize=9)
ax.text(810,-675,'+144',color=green,ha='right',fontsize=9)
pl(feed['poles'],'GRID',amber);pl([feed['poles'][0],[798.096,-758.312,140.22]],'GRID',amber)
pl(feed['checked']+[feed['end']],'ORE',teal,2.4)
for x,y,z in feed['poles']:ax.scatter(x,y,color=amber,s=24)
for x,y,s in [(797,-824,'GRID 3'),(800,-743,'LIFT  +21.76 m'),(842,-711,'ST-102'),(840,-645,'SOUTH')]:
 ax.text(x,y,s,color=ink,fontsize=9)
ax.set(xlim=(770,894),ylim=(-637,-833),aspect='equal',facecolor='#132636')
ax.tick_params(colors=ink);ax.grid(alpha=.1)
for spine in ax.spines.values():spine.set_color('#35546a')
text(.55,.88,'C1    /    CONSTRUCTION',23)
text(.55,.83,'Field issue  01     •     Open floor     •     North up',13,blue)
text(.55,.74,'01    LIMESTONE   /   120 per min',15,teal)
text(.55,.697,'Node 439_1    →    Mk.3 lift    →    ST-102')
text(.55,.658,'94.83 m run    •    Inlet  832.5, −712.5, +145')
text(.55,.573,'02    POWER   /   CIRCUIT 3',15,amber)
text(.55,.53,'North tap    →    four masts    →    east service bay')
text(.55,.491,'17.9 MW hall    +    12 MW miner    •    six spans')
text(.55,.406,'03    MATERIALS   /   HM-1',15,green)
for i,s in enumerate(['101   Iron plates       102   Limestone       103   Screws','104   Concrete                    40/min    →    1A02','105   Reinforced plates      3/min    →    2A01']):
 text(.55,.36-i*.04,s)
text(.55,.18,'345 verified components    •    Deck +144 m',12,blue)
text(.55,.138,'Design rates per factory minute. Enclosure deferred.',10)
text(.55,.10,'Game X east, Y south in metres. DXF uses north-positive Y.',10)
doc.saveas(out/'C1.dxf')
fig.savefig(out/'C1.png',dpi=145)
assert not ezdxf.readfile(out/'C1.dxf').audit().has_errors
