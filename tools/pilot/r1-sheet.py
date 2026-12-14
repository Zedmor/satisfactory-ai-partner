"""North-up site and section from R1's native schedules and actual ground probes."""
from pathlib import Path
import json
import ezdxf
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

root=Path(__file__).resolve().parents[1]/"planner/runs/r1"
site="production/F-R1/"
def read(name):
    return json.loads((root/(name+".json")).read_text())
d=root/site/"cad/R1-field"
plan=read("project")
frame=read(site+"frame")
lay=read(site+"layout")
ground=read("survey/ground")
stamps=read("survey/stamps")
assert len(ground)==267 and all(p["resolved"] for p in ground)
ground+=read("survey/south-inset")
assert len(ground)==282 and len(frame["members"])==232
stair=read("commission/stair")
lit=read("commission/lit")
assert lit["cost"]==read("commission/placed-Works")["delta"]
assert frame["bounds"]==plan["packages"][0]["footprint"]
doc=ezdxf.new("R2018",setup=True)
doc.units=6
ms=doc.modelspace()
for layer,c in [("PROBES",8),("NAMES",7),("FOOTINGS",9),("COLUMNS",4),("JOISTS",5),("SLAB",7),("ROOF",8),("PROCESS",3),("STOCK",6)]:
    doc.layers.add(layer,color=c)
def rect(x,y,z,w,h,layer):
    ms.add_polyline3d([(x+i,-y-j,z)for i,j in [(0,0),(w,0),(w,h),(0,h),(0,0)]],dxfattribs={"layer":layer})
def mark(t,x,y,z,h=.75):
    ms.add_text(t,height=h,dxfattribs={"layer":"NAMES"}).set_placement((x,-y,z))
for p in ground:
    ms.add_point((p.get("sampledX",p["x"]),-p["y"],p["z"]/100),dxfattribs={"layer":"PROBES"})
for layer,c in [("ACCESS",4),("FEEDER",2),("LIGHTING",2)]:
    doc.layers.add(layer,color=c)
def route(points,layer):
    ms.add_polyline3d([(x,-y,z) for x,y,z in points],dxfattribs={"layer":layer})
for a,b in stair["spans"]:route([a,b],"ACCESS")
for segment in stair["path"]:
    x,y,z=segment["p"]
    dz=4 if segment["kind"]=="Stairs" else 0
    for dy in (-2,2):route([[x-2,y+dy,z],[x+2,y+dy,z+dz]],"ACCESS")
for branch in lit["branches"]:
    route([[o+t/100 for o,t in zip(lit["origin"],pt)]for pt in branch],"LIGHTING")
route([[620,-613.6,123],[689.5,-561,147]],"FEEDER")
mark("G3  /  CIRCUIT 3",620,-614,123)
mark("R1 WEST ACCESS    +116 TO +140",624,-607,116)
for pad in frame["pads"]:
    x,y,z=pad["center"]
    rect(x-4,y-4,z+2,8,8,"FOOTINGS")
for m in frame["members"]:
    def xyz(v):return (v[0],-v[1],v[2])
    ms.add_line(xyz(m["p"]),xyz(m["q"]),dxfattribs={"layer":"COLUMNS" if m["role"]=="column" else "JOISTS"})
ink,muted,teal,orange,indigo="#133349","#486579","#00766e","#a54608","#2c5591"
fig=plt.figure(figsize=(16,10),facecolor="#fbfcff")
def label(x,y,s,sz=11,c=ink,bold=False,ha="left"):
    fig.text(x,y,s,size=sz,color=c,weight="bold" if bold else "normal",ha=ha)
label(.05,.936,"R1    /    Radio control and crystal hall",25,ink,True)
label(.05,.895,"HAMBURG   •   SETTING OUT     /     Game metres      +X east      +Y south      +Z up      •      Floor +140 m",12,muted)
label(.953,.944,"BUILT    /    COMMISSIONING",12,orange,True,"right")
label(.953,.907,"North is up     ↑",12,ink,True,"right")
a=fig.add_axes([.064,.473,.644,.345])
a.set_xlim(684,852)
a.set_ylim(-556,-612)
a.set_aspect("equal")
a.set_xticks(range(688,849,16))
a.set_yticks(range(-608,-559,8))
a.xaxis.tick_top()
a.grid(color="#e1e9ef",linewidth=.8)
a.set_axisbelow(True)
for p in frame["pads"]:
    x,y,z=p["center"]
    a.scatter(x,y,color="#c6d1db",s=38,marker='s')
for t in stamps["schedule"]:
    x,y,z=t["xyz"]
    w,h,_=t["size"]
    rect(x-w/2,y-h/2,z,w,h,"SLAB" if z==140 else "ROOF")
    mark(t["id"],x-3,y+h/2-1,z)
    if z==140:
        a.add_patch(Rectangle((x-w/2,y-h/2),w,h,ec=ink,fc="none",lw=1.45))
        a.text(x,y+h/2-3,t["id"].split("-")[1]+"    "+str(x)+", "+str(y),size=10,color=ink,ha="center",va="center",weight="bold")
for m in lay["floors"][0]["machines"]:
    x,y=688+m["x"],-608+m["y"]
    w,h=m["w"],m["l"]
    assert m["yaw"]==0
    stock=m["role"]=="storage"
    c=(orange if m["tag"]=="ST-106" else indigo) if stock else teal
    rect(x-w/2,y-h/2,140,w,h,"STOCK" if stock else "PROCESS")
    mark(m["tag"],x-w/2+.3,y,140,.65)
    a.add_patch(Rectangle((x-w/2,y-h/2),w,h,color=c))
    a.text(x,y,m["tag"].split("-")[-1] if stock else m["tag"],color="white",weight="bold",size=9,ha="center",va="center",rotation=90 if stock or w<9 else 0)
label(.065,.437,"CN-101    Quartz crystals       /       MN-101    Oscillators       /       MN-102    Radio controls",12,teal,True)
label(.065,.406,"Light squares show the 48 bearings. S3 south pads sit 4 m inland. Floor labels identify zones of one installed assembly.",10,muted)
b=fig.add_axes([.064,.139,.644,.191])
xs=sorted({v["x"]for v in ground})
col=[[p["z"]/100 for p in ground if p["x"]==x] for x in xs]
b.fill_between(xs,[min(g) for g in col],[max(g) for g in col],color="#b0dacf")
b.plot(xs,[max(g) for g in col],color=teal,lw=1.3)
for p in frame["pads"]:
    x,y,z=p["center"]
    if y==-604:
        b.add_patch(Rectangle((x-4,z-2),8,4,color="#71879c",alpha=.58))
for m in frame["members"]:
    p,q=m["p"],m["q"]
    if p[1]==q[1]==-604:
        b.plot([p[0],q[0]],[p[2],q[2]],color=ink,lw=1.55)
b.plot([688,848],[139.6]*2,lw=4,color=ink)
b.set(xlim=(684,852),ylim=(114,143),xticks=range(688,849,16))
for ax in [a,b]:
    ax.tick_params(labelsize=9,colors=muted)
    for spine in ax.spines.values():spine.set_color("#dce4ec")
label(.064,.348,"NORTH FRAME    /    Y −604 m      •      Shaded band shows ground across the whole site",11,ink,True)
label(.064,.067,"282 hall probes     •     8 frame stamps     •     1 hall assembly     •     1 stair bridge     •     1,054 stamped parts and a field power line",10,muted)
for y,title,rows in [
    (.818,"01    /    Stock at the east end",["101    Aluminum casings   ·   32/min","102    Cable   ·   14/min","103    Computers   ·   2/min","104    Raw quartz   ·   30/min","105    Reinforced plates   ·   2.5/min","106    Radio controls out   ·   2/min"]),
    (.54,"02    /    Installed works",["West door at 688, −604, +140.","Six flights from G3 at +116.","Hall origin 768, −584, +140.","Build anchor 1 m south of origin.","16 lights on two branches.","21 internal cables and 8 belt routes."]),
    (.263,"03    /    Operating checks",["Circuit 3 via the G3 east pole.","Reserve 151 MW including margin.","Keep 60 quartz/min going to P1.","Verify computer supply for R1.","Check receipt at ST-106."])]:
    label(.733,y,title,14,ink,True)
    for i,s in enumerate(rows):label(.733,y-.041-.033*i,s,10.5,orange if s.startswith("106") else muted)
assert not doc.audit().has_errors
doc.saveas(d.with_suffix(".dxf"))
fig.savefig(d.with_suffix(".png"),dpi=145)
