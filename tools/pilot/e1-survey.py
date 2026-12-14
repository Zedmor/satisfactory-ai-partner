"""E1 setting-out study. Actual terrain contacts under the proposed stamp grid."""
from pathlib import Path
import json
import math
import ezdxf
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle

root = Path(__file__).resolve().parents[1]/"planner/runs/e1"
def read(name):
    return json.loads((root/name).read_text())

p=next(p for p in read("project.json")["packages"] if p["id"]=="F-E1")
box=p["footprint"]
x,y,z=box["x0"],box["y0"],box["z"]
assert (x,y,z,box["x1"],box["y1"])==(688,-704,140,808,-664)
d=root/"production/F-E1/cad/E1-survey"
machines=read("production/F-E1/layout.json")["floors"][0]["machines"]
tiles=read("production/F-E1/bp/manifest.json")["tiles"]
points=read("survey/ground.json")+read("survey/centres.json")
assert len(points)==171 and all(a["resolved"] for a in points)
assert {(a["x"],a["y"]) for a in points}=={(u,v) for i in (0,4) for u in range(x+i,x+121,8) for v in range(y+i,y+41,8)}
ground=[a["z"]/100 for a in points]
assert max(ground)<z-4
dwg=ezdxf.new("R2018",setup=True)
dwg.units=6
ms=dwg.modelspace()
for k,c in [("PROBES",8),("FLOOR",5),("PROCESS",3),("INTAKE",4),("OUT",30),("RESERVE",9),("NAMES",7)]:
    dwg.layers.add(k,color=c)
def frame(x1,y1,w,h,layer):
    ms.add_polyline3d([(x1+i,-y1-j,z) for i,j in ((0,0),(w,0),(w,h),(0,h),(0,0))],dxfattribs={"layer":layer})
def tag(a,b,t):
    ms.add_text(t,height=1,dxfattribs={"layer":"NAMES"}).set_placement((a,-b,z))
for a in points:
    ms.add_point((a["x"],-a["y"],a["z"]/100),dxfattribs={"layer":"PROBES"})
ink,grey,teal,blue,orange="#153349","#546e80","#007065","#26679e","#af510e"
fig=plt.figure(figsize=(15.2,9),facecolor="#fcfdff")
def note(u,v,text,size=11,c=ink,**kw):
    fig.text(u,v,text,fontsize=size,color=c,**kw)
note(.05,.925,"E1    /    Elevator assembly hall",25,weight="bold")
kit=read("production/F-E1/frame.json")
assert len(kit["pads"])==16 and len(kit["members"])==120
assert read("commission/placed-E1-Frame.json")["delta"]==kit["cost"]
assert read("commission/placed-Works.json")["delta"]==read("commission/startup.json")["cost"]
note(.05,.878,"INSTALLED HALL    /    G3 FEEDER     •     Game metres     /     North up     /     Y increases south",12,grey)
assert len(read('commission/e1-asbuilt.json')['machines'])==3
note(.95,.923,"PHASE 4    /    BOTH LINES FITTED",12,orange,ha="right",weight="bold")
dwg.layers.add("FEEDER",color=2)
ms.add_line((620,613.6,123),(689.5,665,147),dxfattribs={"layer":"FEEDER"})
tag(689.5,-665,"G3")
walk=read("commission/stair.json")
assert read("commission/placed-Stair.json")["delta"]==walk["cost"]
for name,color in (("LANDINGS",4),("WALK_FRAME",8),("WALK_AXIS",3)):
    dwg.layers.add(name,color=color)
def segment(line,layer):
    ms.add_polyline3d([(u,-v,h) for u,v,h in line],dxfattribs={"layer":layer})
for leg in walk["spans"]:
    segment(leg,"WALK_FRAME")
for pad in walk["pads"]:
    u,v,h=pad["center"]
    for offset in [-2,2]:
        segment([(u+i,v+j,h+offset) for i,j in [(-4,-4),(4,-4),(4,4),(-4,4),(-4,-4)]],"FOOTINGS")
for tile in walk["path"]:
    u,v,h=tile["p"]
    rise=4 if tile["kind"]=="Stairs" else 0
    segment([(u+i,v+j,h+(rise if i>0 else 0)) for i,j in [(-2,-2),(2,-2),(2,2),(-2,2),(-2,-2)]],"LANDINGS")
segment([(624,-616,116),(628,-616,116),(652,-616,140),(658,-616,140),(658,-700,140),(688,-700,140)],"WALK_AXIS")
a=fig.add_axes([.062,.405,.60,.415])
a.set_aspect("equal")
a.set_xlim(x-3,x+123)
a.set_ylim(y+49,y-3)
a.set_xticks(range(x,x+121,8))
a.set_yticks(range(y,y+49,8))
a.tick_params(labelsize=9,colors=grey)
a.xaxis.tick_top()
a.set_axisbelow(True)
a.grid(color="#e7edf2")
dwg.layers.add("FRAME",color=8)
dwg.layers.add("FOOTINGS",color=9)
for pad in kit["pads"]:
    u,v,h=pad["center"]
    a.scatter(u,v,color="#768da1",s=38,marker="s")
    for dz in (-2,2):
        ms.add_polyline3d([(u+i,-v-j,h+dz) for i,j in [(-4,-4),(-4,4),(4,4),(4,-4),(-4,-4)]],dxfattribs={"layer":"FOOTINGS"})
for m in kit["members"]:
    ms.add_line(*(tuple((i,-j,k))for i,j,k in [m["p"],m["q"]]),dxfattribs={"layer":"FRAME"})
frame(x,y+48,120,40,"RESERVE")
tag(x+3,y+51,"Future bay / no foundations ordered")
for u in tiles:
    i,j,h=u["originBuiltM"]
    assert j==20
    if h:continue
    frame(x+i-20,y,40,40,"FLOOR")
    a.add_patch(Rectangle((x+i-20,y),40,40,edgecolor=ink,fc="none",lw=1.4))
    a.text(x+i,y+35,u["id"]+"   /   "+str(x+i)+", "+str(y+j),ha="center",size=10,weight="bold",color=ink)
    tag(x+i-8,y+35,u["id"])
for m in machines:
    assert m["yaw"]==0
    u,v=x+m["x"],y+m["y"]
    k=m["tag"]
    w,h=m["w"],m["l"]
    layer,c=("PROCESS",teal) if k.startswith("AS") else ("OUT",orange) if k in {"ST-106","ST-107"} else ("INTAKE",blue)
    frame(u-w/2,v-h/2,w,h,layer)
    tag(u-2,v,k)
    a.add_patch(Rectangle((u-w/2,v-h/2),w,h,facecolor=c,ec=c))
    a.text(u,v,k[-3:],ha="center",va="center",color="white",size=10,weight="bold",rotation=0 if w>6 else 90)
a.annotate("G3",xy=(688,-700),xytext=(682,-700),ha="right",va="center",color=teal,weight="bold",arrowprops=dict(arrowstyle="->",color=teal))
for u,t,c in [(x+30,"ASSEMBLERS",teal),(x+74,"INBOUND",blue),(x+105,"OUT",orange)]:
    a.text(u,y+26,t,size=10,ha="center",color=c,weight="bold")
a.axhspan(y+40,y+48,color="#e5f1f6")
a.text(x+60,y+45,"8 m service strip     /     Keep the next 40 m clear for expansion",ha="center",size=10,color=ink)
for sp in a.spines.values():sp.set_visible(False)
note(.692,.803,"01   /   Assembly clocks",14,weight="bold")
for i,m in enumerate(machines[:3]):
    c=teal
    note(.692,.76-.037*i,m["tag"]+"   "+m["item"],10,c)
    note(.952,.76-.037*i,f'{100*m["clock"]:.2f}%',10,c,ha="right")
note(.692,.61,"02   /   Startup batch loaded",14,weight="bold")
for i,m in enumerate(p["docks"]["input"]):
    note(.692,.567-.036*i,m["tag"]+"   "+m["item"],10,blue)
    note(.952,.567-.036*i,{"ST-101":"100","ST-102":"50","ST-103":"60","ST-104":"25","ST-105":"100"}[m["tag"]],10,blue,ha="right",weight="bold")
note(.062,.337,"03   /   Ground beneath the floor",14,weight="bold")
b=fig.add_axes([.065,.115,.58,.18])
xs=sorted({a["x"] for a in points})
zs=[[a["z"]/100 for a in points if a["x"]==u] for u in xs]
b.fill_between(xs,[min(v) for v in zs],[max(v) for v in zs],color="#abcec5")
b.plot(xs,[max(v) for v in zs],color=teal)
b.axhline(z,color=ink,lw=2)
for m in kit["members"]:
    p0,p1=m["p"],m["q"]
    if p0[1]==p1[1]==-692:
        b.plot([p0[0],p1[0]],[p0[2],p1[2]],lw=1.35,color=grey)
for pad in kit["pads"]:
    u,v,h=pad["center"]
    if v==-692:b.add_patch(Rectangle((u-4,h-2),8,4,color=grey,alpha=.56))
b.text(690,140.6,"Installed floor +140 m      /      North row at Y −692 m",color=ink,size=9)
b.set(xlim=(688,808),ylim=(119,142),xticks=range(688,809,16))
b.tick_params(colors=grey,labelsize=9)
for sp in b.spines.values():sp.set_visible(False)
note(.062,.057,f"171 probes    /    Ground {min(ground):.1f}–{max(ground):.1f} m    /    16 footings and 120 members    /    Paid 80 concrete and 353 steel beams",10,grey)
note(.692,.337,"04   /   Commissioning",14,weight="bold")
unlocks=read("unlocks.json")
tech=set(unlocks["schematics"])
for name,key in [("Control System Development","7-5"),("Nuclear Power","8-1")]:
    if name in unlocks.get("planned",[]):tech.discard("Schematic_"+key+"_C")
for i,t in enumerate(["106   Assembly Director System     0.5/min","107   Magnetic Field Generator       0.5/min","","Allow 32 MW with lighting and margin.","G3   /   Circuit 3   /   Four cable","Shared north receiver to elevator input 5.",
        "Initial lots   /   25 systems and 40 generators",
        "Nuclear Power   /   "+("unlocked" if "Schematic_8-1_C" in tech else "needed for rods")]):
    note(.692,.292-.032*i,t,10,orange if i<2 else grey)
assert not dwg.audit().has_errors
dwg.saveas(d.with_suffix(".dxf"))
fig.savefig(d.with_suffix(".png"),dpi=165)


# Separate approach drawing so the machine chart remains readable at the same scale.
plt.close(fig)
from matplotlib.ticker import MultipleLocator
fig,ax=plt.subplots(figsize=(10,7),facecolor="white")
fig.subplots_adjust(top=.84,bottom=.13,left=.1,right=.94)
note(.065,.92,"G3    /    North bridge to E1",20,weight="bold")
note(.065,.875,"West gate at +140 m     •     Grid spacing 10 m     •     Game coordinates     •     North up",10,grey)
ax.set(xlim=(590,730),ylim=(-594,-718),aspect='equal')
ax.set_axisbelow(True)
for axis in [ax.xaxis,ax.yaxis]:
    axis.set_major_locator(MultipleLocator(10))
ax.grid(color='#e2eaf0')
ax.tick_params(labelsize=8,colors=grey)
for s in ax.spines.values():s.set_visible(False)
for x0,y0,width,depth,k in [(600,-636,24,32,'G3'),(688,-704,50,40,'E1'),(688,-608,50,24,'R1')]:
    ax.add_patch(Rectangle((x0,y0),width,depth,facecolor='#d4e5ef',edgecolor=blue))
    ax.text(x0+10,y0+10,k,color=ink,size=13,weight='bold')
ax.plot([624,688],[-604,-604],color=grey,lw=3)
ax.plot([620,689.5],[-613.6,-665],color=orange,ls='--',lw=2)
ax.text(670,-661,'G3 feeder',color=orange,size=9,ha='center')
for x0,y0 in {tuple(s["center"][:2])for s in walk["pads"]}:
    ax.add_patch(Rectangle((x0-4,y0-4),8,8,fc='#879ba9',ec='white'))
ax.plot([624,658,658,688],[-616,-616,-700,-700],color=teal,lw=5,solid_capstyle='butt')
for x0 in range(629,653,2):ax.plot([x0,x0],[-618,-614],color='white',lw=1)
for x0,y0,label in [(626,-610,"Start  +116"),(660,-610,"+140"),(661,-705,"West gate →"),(639,-621,"Stairs"),(636,-599,"R1 stair")]:
    ax.text(x0,y0,label,color=ink,size=9,weight='bold')
checks=read("commission/walk-test.json")
assert len(checks)==298 and all(c["safe"]for c in checks)
ax.text(596,-691,"37 walkway sections\n40 steel members\n11 foundation blocks\n7 support locations",size=10,color=ink,linespacing=1.6,va="top")
ax.text(596,-658,"298 collision checks passed\nWalkthrough pending",size=10,color=teal,linespacing=1.5)
note(.065,.04,"From G3 take the northern stairs. Turn left at the top and right at the far end. The lower branch leads to R1.",10,ink)
fig.savefig(d.with_name("E1-access.png"),dpi=180)
