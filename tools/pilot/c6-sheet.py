"""C6 installation from paid Mk.2 assemblies and save verification."""
from pathlib import Path
import json

import ezdxf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

root = Path(__file__).resolve().parents[1] / "planner/runs/c6-powder"
def read(k):
    return json.loads((root / (k + ".json")).read_text())

out = root / "site-cad"
box = read("project")["packages"][0]["footprint"]
assert box == dict(x0=1356, x1=1484, y0=44, y1=68, z=176)
layout = read("production/F-C6/layout")
machines = layout["floors"][0]["machines"]
hall = read("commission/bearing")["hall"]
works, feed, proof = [read("commission/" + k) for k in ("works","feed","c6-asbuilt")]
assert len(hall) == 20 and len(machines) == 11
assert sum(c["count"] for c in proof["checks"]) == 707 and len(proof["wires"]) == 2
path = [p for i,p in enumerate(feed["line"]) if not i or p != feed["line"][i-1]]
assert path[-1] == [1461.5,50.5,177] and len(proof["path"]) == 13
assert layout["facility"]["docks"]["output"][0]["capacityItems"] >= 20000
ink, gray, green, ore, blue = "#122d40", "#486276", "#007564", "#b74a10", "#2455ad"
fig = plt.figure(figsize=(15, 9), facecolor="#f5f8fa")
ax = fig.add_axes([.064,.29,.61,.56])
ax.set(xlim=(1338,1606), ylim=(174,6), xlabel="World X  /  east, m", ylabel="World Y  /  south, m")
ax.set_aspect("equal")
ax.grid(color="#dce6eb", lw=.7)
ax.set_axisbelow(True)
ax.spines[:].set_color("#9fb2bc")
doc = ezdxf.new("R2010", setup=True)
doc.units = 6
ms = doc.modelspace()
for layer,c in [("COLUMN",3),("DECK",7),("ORE_MK3",30),("FRAME",9),("POWER",140),("LIVE_W1",5),("NOTES",8)]:
    doc.layers.add(layer, color=c)

def xyz(p):
    return p[0], -p[1], p[2]

def draw(pts,layer,col,style="-",width=1.5):
    ms.add_polyline3d([xyz(p) for p in pts], dxfattribs={"layer":layer})
    ax.plot(*zip(*(p[:2] for p in pts)),ls=style,color=col,lw=width)

def label(x,y,z,t,col=ink,ha="left"):
    ms.add_text(t,height=1.8,dxfattribs={"layer":"NOTES"}).set_placement((x,-y,z))
    ax.text(x,y,t,color=col,size=10,weight="bold",ha=ha)

draw([(1356,44,176),(1484,44,176),(1484,68,176),(1356,68,176),(1356,44,176)],"DECK",green)
ax.add_patch(Rectangle((1356,44),128,24,fc="#d9eeea",ec="none"))
for stamp in (works,feed):
    for v in stamp["members"]:
        ms.add_line(xyz(v["p"]),xyz(v["q"]),dxfattribs={"layer":"FRAME"})
    for pad in stamp["pads"]:
        x,y,z=pad["center"]
        ms.add_point(xyz((x,y,z)),dxfattribs={"layer":"COLUMN"})
        ax.scatter(x,y,s=14,color=gray,zorder=2)
for w in proof["wires"]:
    draw([[v[k]/100 for k in "xyz"] for v in w["sockets"]],"POWER",blue,"-",1.6)
for row in hall:
    assert len(row)==5 and all(v[3]=="LandscapeStreamingProxy" and v[4] for v in row)
    heights = [p[2] for p in row]
    assert max(heights)-min(heights)<1.5
    x,y,z = row[0][:3]

    ax.scatter(x,y,s=25,fc=green,ec="white",zorder=4)
label(1356,39,176,"C6    /    128 × 24 m    +176",green)
label(1362,78,176,"20 hall footings",green)
label(1461.5,29,177,"ST-101",ore,"center")
draw([(1512,220,145),(1520,156,171),(1536,96,175),(1526.28,53.66,169.67)],"LIVE_W1",blue)
for x,y in [(1520,156),(1536,96)]:
    ax.scatter(x,y,s=32,color=blue)
label(1532,90,175,"W1  /  live",blue,"right")
for x,y,t in [(1499,47,"515   C5"),(1526,52,"513   W1")]:
    ax.scatter(x,y,s=50,color=gray)
    label(x-11,y-(12 if x==1499 else 24),155,t,gray)
draw(path,"ORE_MK3",ore,"-",2.4)
ax.scatter(1577.38,148.78,s=85,c=ore)
label(1544,19,186,"Circuit 3",blue)
label(1597,141,154,"514   /   240 ore",ore,"right")
label(1456,102,169,"Below deck  +169",ore,"right")
label(1528,142,164,"+164",ore)
label(1527,166,171,"W1 crossing",blue)
def text(x,y,t,c=ink,s=12,b=False):
    fig.text(x,y,t,fontsize=s,color=c,weight="bold" if b else "normal",va="top")

text(.05,.964,"PHASE 4    /    COPPER POWDER                                         INSTALLATION    02     •     SAVE VERIFIED",green,12,True)
text(.05,.921,"C6    East copper works",ink,27,True)
next_steps = ("Confirm sustained 40 powder/min.\nCheck the ST-102 dispatch rate." if proof["fitted"]
              else "Unlock Particle Enrichment.\nFit CN-101 and verify powder output.")
for y,k,v in [
 (.826,"01   /   Dedicated supply","Pure node 514 · Mk.2 miner\n15 MW · 240 ore/min capacity.\nKeep 513 and 515 on existing lines."),
 (.652,"02   /   Production","8 smelters at full clock\n1 constructor set to 80%\nTarget   240 ingots → 40 powder/min"),
 (.478,"03   /   Storage","ST-101 · 4,800 ore, 20 minutes\nST-102 · 24,000 powder capacity\nFull order · 20,000 for 100 pasta"),
 (.304,"04   /   Hold points",next_steps+"\nClear foliage and add access stairs.")]:
    text(.705,y,k,green,13,True)
    text(.705,y-.039,v,ink,11)
text(.064,.193,"MK.3 ORE CONVEYOR    /    256.3 m    •    9 BELTS    •    2 LIFTS",ore,12,True)
text(.064,.153,"Mk.3 from the west outlet. Pass under W1 at +164 m, then rise to +169 m.\nTurn north beneath the hall. Return through a lift to ST-101 at +177 m.\nSave confirms all 12 connections, the mine on 514 and both external power lines.",gray,12)
text(.705,.123,"8 h 20 min",ink,20,True)
text(.705,.078,"Ideal runtime at 40 powder/min",gray,11)
doc.saveas(out/"C6-survey.dxf")
fig.savefig(out/"C6-survey.png",dpi=145)
