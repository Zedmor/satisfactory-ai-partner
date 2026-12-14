"""Draw R2 on the issued roof grid and dimension the access truss."""
from pathlib import Path
import json
import ezdxf
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle
root=Path(__file__).resolve().parents[1]/'planner/runs/r2'
def read(n):return json.loads((root/(n+'.json')).read_text())
core,bridge=read('commission/core'),read('commission/bridge')
project=read('project')
site,feed=project['packages']
assert site['footprint']==dict(x0=688,x1=792,y0=-704,y1=-664,z=158)
doc=ezdxf.new('R2018',setup=True)
doc.units=6
ms=doc.modelspace()
bg='#101a25';ink='#f7f6eb';blue='#79c5ff';mint='#58dec1';amber='#ffba66';steel='#628095'
fig=plt.figure(figsize=(16,10),facecolor=bg)
plan=fig.add_axes([.065,.46,.88,.37],facecolor=bg)
elev=fig.add_axes([.065,.135,.53,.20],facecolor=bg)
for ax in [plan,elev]:
 ax.set_aspect("equal")
 for s in ax.spines.values():s.set_visible(False)
 ax.tick_params(colors=steel,labelsize=9,length=0)
 ax.grid(color='#243749',lw=.6,zorder=0)
def label(x,y,t,n=12,c=ink):
 fig.text(x,y,t,fontsize=n,color=c,weight='bold')
def draw(key,points,col,ax=plan,lw=1.4):
 if key not in doc.layers:doc.layers.add(key,color={'ROOF':8,'BINS':2,'MACHINES':4,'FEEDER':1}.get(key,3))
 ms.add_polyline3d([(x,-y,z) for x,y,z in points],dxfattribs={'layer':key})
 if ax is not None:
  ax.plot(*zip(*[(p[0],p[1 if ax==plan else 2]) for p in points]),lw=lw,color=col)
def box(x,y,w,h,key,c,t=''):
 x0,y0=x-w/2,y-h/2
 draw(key,[(x0+dx,y0+dy,158) for dx,dy in [(0,0),(w,0),(w,h),(0,h),(0,0)]],c)
 plan.add_patch(Rectangle((x0,y0),w,h,fc=c,alpha=.12))
 if t:
  plan.text(x,y,t,ha="center",va="center",color=c,weight="bold",fontsize=9)
  ms.add_text(t,height=1,dxfattribs={'layer':key}).set_placement((x-2.5,-y,158.3))
label(.054,.935,'HAMBURG    /    PHASE 4                                       R2    /    AS BUILT                                     01   +   WORLD METRES',13,mint)
label(.053,.865,'Computer production above E1',31)
label(.694,.878,'+158 m     /     104 × 40 m     /     2 × 70%',14,amber)
plan.set(xlim=(684,838),ylim=(-660,-708))
box(740,-684,104,40,'ROOF',steel)
box(800,-684,16,40,'TERRACE',steel)
for i,(_,p) in enumerate(core['machines']):box(*p[:2],18,10,'MACHINES',mint,'MN-10'+str(i+1))
for i,p in enumerate(core['bins']):box(*p[:2],5,10,'BINS',amber if i<3 else blue,'10'+str(i+1))
for x,y,z in core['poles']:plan.scatter(x,y,marker='s',s=38,color=amber)
draw('FEEDER',feed['ends'],amber)
for a,b in zip(core['poles'],core['poles'][1:]):draw('POWER',[(x,y,z+7) for x,y,z in (a,b)],amber)
for a in bridge['members']:
 draw('TRUSS' if a['p'][2]<158 else 'GUARD', [a['p'],a['q']],steel,plan,.75)
 if a['p'][1]<-698 and a['p'][0]>=808:
  elev.plot([a[k][0]for k in ('p','q')],[a[k][2]for k in ('p','q')],c=steel,lw=2)
route=[(792,-700,158),(808,-700,158),(816,-700,158),(820,-700,160),(832,-700,160)]
draw('ACCESS',route,mint,lw=3)
elev.plot([p[0]for p in route],[p[2]for p in route],color=mint,lw=3)
for x,y,s,c in [(687,-705,'NORTH   ↑',ink),(694,-666,'WEST FEED   /   CIRCUIT 3',amber),(738,-670,'101   CABLE      102   BOARDS      103   PLASTIC      104   COMPUTER',ink),(793,-695,'EAST TERRACE',steel),(809,-703,'TO C2   →',mint)]:
 plan.text(x,y,s,fontsize=9,color=c,weight='bold')
label(.064,.381,'01    /    East bridge    ·    section looking south',15,mint)
elev.set(xlim=(790,835),ylim=(153,163))
elev.text(793,159,'E1 ROOF   +158',color=ink,fontsize=10)
elev.text(821,161,'C2   +160',color=ink,fontsize=10)
label(.642,.38,'02    /    Material flow per factory minute',14,amber)
for i,t in enumerate(['28 cable   ·   14 circuit boards   ·   56 plastic','3.5 computers to R1 ST-103 at full feed','Use the west side of C2 at 832, −700, 160.','Inspect the tree and the crossing on foot.']):label(.642,.32-.051*i,t,11)
label(.062,.069,'328 installed parts    /    12 belt routes    /    7 internal wires    /    65 roof panels reused    /    96 MW allowance',13)
label(.062,.027,'Symbols show equipment centres. Drawing Y is north-positive in DXF. In-world Y increases south. Input lots and dispatch use the local pilot.',10,steel)
out=root/'site-cad'
fig.savefig(out/'R2.png',dpi=135)
doc.saveas(out/'R2.dxf')
assert not ezdxf.readfile(out/'R2.dxf').audit().errors
