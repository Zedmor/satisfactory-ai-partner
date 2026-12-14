"""Issue the measured O2 pipeline route from placed stamps and dry checks."""
import json, math
from pathlib import Path
import ezdxf
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle

root = Path(__file__).resolve().parents[1]/"planner/runs/o2"
def read(name):
    return json.loads((root/"commission"/(name+".json")).read_text())
main, rec = read("main"), read("verified-main")
trace = [main["start"], *read("main-trace"), main["end"]]
assert sum(r["count"] for r in rec["kits"]) == 49
s = [0]
for a,b in zip(trace,trace[1:]):
    s.append(s[-1]+math.dist(a,b))
assert abs(s[-1]-rec["length"]) < .01 and abs(s[-1]-s[-2]-8)<.01
doc = ezdxf.new("R2010",setup=True)
doc.units=6
ms=doc.modelspace()
for name,color in [("MAIN",30),("FIELD_TEST",1),("PIER",8),("STEEL",4),("TEXT",7)]:
    doc.layers.add(name,color=color)
def xyz(a):
    return a[0],-a[1],a[2]
def path(pts,layer):
    ms.add_polyline3d(list(map(xyz,pts)),dxfattribs={"layer":layer})
def label(point,text):
    ms.add_text(text,height=1.3,dxfattribs={"layer":"TEXT"}).set_placement(xyz(point))
navy,steel,white,amber,red,cyan="#0b1927","#94adc3","#f1f7ff","#ffb85b","#ff7468","#69ddcb"
plt.rcParams.update({"text.color":white,"axes.facecolor":navy,"axes.labelcolor":steel,"xtick.color":steel,"ytick.color":steel})
fig=plt.figure(figsize=(14,9),facecolor=navy)
def txt(x,y,text,c=white,fs=12,bold=False):
    fig.text(x,y,text,fontsize=fs,color=c,weight="bold" if bold else "normal")
txt(.045,.934,"HAMBURG     /     O2-A      +      PIPEWORK                                        FIELD RECORD     03",cyan,12,True)
txt(.044,.864,"Shore crossing",white,31,True)
txt(.045,.817,"Crude oil   /   Extractor to refinery inlet tank   /   Metres",steel,13)
a=fig.add_axes([.045,.116,.405,.65])
b=fig.add_axes([.51,.425,.44,.244])
for ax in [a,b]:
    ax.grid(alpha=.12)
    for side in ax.spines.values():side.set_color("#304659")
a.set(xlim=(444,596),ylim=(14,232),aspect="equal",xlabel="East   /   X",ylabel="North   /   −Y")
for footing in main["pads"]:
    x,y,z=footing["center"]
    a.add_patch(Rectangle((x-4,-y-4),8,8,facecolor="#284359",edgecolor=steel,lw=.65))
    path([[x+i,y+j,z] for i,j in [(-4,-4),(4,-4),(4,4),(-4,4),(-4,-4)]],"PIER")
for r in main["members"]:
    path([r["p"],r["q"]],"STEEL")
    a.plot(*zip(*(xyz(p)[:2] for p in [r["p"],r["q"]])),c=cyan,lw=1.4)
for idx,col,layer in [(slice(None,-1),amber,"MAIN"),(slice(-2,None),red,"FIELD_TEST")]:
    path(trace[idx],layer)
    a.plot(*zip(*(xyz(p)[:2] for p in trace[idx])),lw=2.8,c=col)
    b.plot(s[idx],[p[2] for p in trace[idx]],lw=3,c=col)
for p,name,xy in [(trace[0],"Extractor",(507,51)),(trace[-1],"Tank inlet",(465,212)),(trace[-2],"8 m joint",(556,186))]:
    label(p,name)
    a.annotate(name,xy=xyz(p)[:2],xytext=xy,color=white,fontsize=10,arrowprops={"arrowstyle":"-","color":steel})
    a.scatter(*xyz(p)[:2],c=white,s=18,zorder=4)
a.text(454,68,"West bank",color=steel,rotation=90)
a.text(499,151,"Crossing",color=steel)
a.text(558,81,"N ↑",fontsize=13,color=cyan)
b.set(xlim=(-5,280),ylim=(132,142),xlabel="Distance from intake (m)",ylabel="Elevation Z (m)")
txt(.51,.857,f"{s[-1]:.1f} m",amber,27,True)
txt(.685,.857,"8 pipes",white,24,True)
txt(.83,.857,"13 piers",white,24,True)
txt(.51,.785,"LONGITUDINAL PROFILE     /     6.08 m rise to crest",cyan,12,True)
txt(.51,.73,"Inlet Z 133.67      •      Crest Z 139.75      •      Tank Z 137.75",steel)
txt(.51,.30,"IN SERVICE     /     Crude flow verified",cyan,14,True)
txt(.51,.25,"All nine joints saved. The final pipe belongs to network 24.",white)
txt(.51,.217,"Its ports report 34. Leave the working joint in place.",white)
txt(.51,.143,"MATERIALS     /     Six installed blueprints",cyan,12,True)
txt(.51,.10,"65 concrete     •     42 steel beams     •     68 copper sheets",white)
txt(.045,.035,rec["save"]+"     /     SHA-256   "+rec["hash"][:18]+"     /     Pipe centreline and support axes",steel,10)
out=root/"site-cad"
doc.saveas(out/"O2-main.dxf")
assert not ezdxf.readfile(out/"O2-main.dxf").audit().errors
fig.savefig(out/"O2-main.png",dpi=150)
