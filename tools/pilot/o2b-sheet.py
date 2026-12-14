"""Field record of the O2B commissioning. CAD coordinates in metres, Y north."""
from pathlib import Path
import json

import ezdxf
from ezdxf import units
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[1] / "planner/runs/o2b"
out = root / "site-cad"
out.mkdir(exist_ok=True)
def read(k):
    return json.loads((root / "commission" / (k + ".json")).read_text())

check = read("installation-check")
assert check["connected"] and check["span"]["length"] == 37
trunk = check["trunk"]
assert len(trunk["lines"]) == 6
process = read("process")
doc = ezdxf.new("R2010", setup=True, units=units.M)
cad = doc.modelspace()
fig = plt.figure(figsize=(15, 10), facecolor="#0d1d2b")
ax = fig.add_axes([.04, .10, .43, .77], facecolor="#12293b")
ink, grey, aqua, amber, blue = "#f0f7fb", "#acc1d1", "#60ebcb", "#ffd074", "#6fc8ff"
ax.set(xlim=(1680, 1750), ylim=(790, 940), aspect="equal")
ax.grid(alpha=.14)
ax.tick_params(colors=grey)
ax.set_xlabel("East  /  m", color=grey)
ax.set_ylabel("North  /  m", color=grey)
for layer, c in [("DECK",8), ("PIVOT",7), ("CRUDE",4), ("POWER",2), ("OPEN",1), ("NOTES",7)]:
    doc.layers.add(layer, color=c)

def line(points, layer, color, width=2):
    pts = [(x,-y,z) for x,y,z in points]
    cad.add_polyline3d(pts, dxfattribs={"layer":layer})
    ax.plot(*zip(*[p[:2] for p in pts]), color=color, lw=width, ls="--" if layer=="OPEN" else "-")

def mark(p, tag, color=ink, side=1):
    x,y,z=p
    cad.add_circle((x,-y,z), .55, dxfattribs={"layer":"PIVOT"})
    cad.add_text(tag, height=.85, dxfattribs={"layer":"NOTES"}).set_placement((x+1,-y+1,z))
    ax.scatter(x,-y, s=45, color=color, zorder=6)
    ax.annotate(tag,(x,-y),xytext=(7*side,0),textcoords="offset points",
                va="center",ha="left" if side==1 else "right",color=color,size=9,weight="bold")

for x,y,w,h in [(1688,-932,40,136),(1730,-888,8,8)]:
    line([(x+i,y+j,18) for i,j in [(0,0),(w,0),(w,h),(0,h),(0,0)]],"DECK",grey,1)
for pad in read("frame")["pads"]:
    x,y,z=pad["center"]
    cad.add_point((x,-y,z),dxfattribs={"layer":"DECK"})
    ax.scatter(x,-y,marker="+",s=25,color=grey,alpha=.55)
for i, m in enumerate(process["machines"]):
    mark(m["at"], "P"+str(i+1) if i<4 else "RF", ink, -1)
for i,g in enumerate(process["sets"]):
    mark(g["at"], "G"+str(i+1), blue)
    line([g["inlet"],g["tie"]],"POWER",blue,1.1)
def metres(q):
    return [q[k]/100 for k in "xyz"]
for n in (1,2):
    line([metres(p) for p in read("leg-route"+str(n))["trace"]],"CRUDE", aqua)
lead = [metres(p) for p in read("pump-lead")["sockets"]]
line(lead,"POWER",amber)
line([metres(p) for p in read("pump-span")["sockets"]],"POWER",amber)
mark(metres(read("pump")["receipt"]["position_cm"]), "444", aqua)
mark(metres(read("riser-ports")["loc"]), "B", aqua)
mark(process["inlet"], "IN", aqua, -1)
mark(process["dispatch"], "OUT", ink)

def txt(y,s,c=ink,size=14,bold=False):
    fig.text(.50,y,s,color=c,fontsize=size,weight="bold" if bold else "normal")
fig.text(.05,.926,"O2B   /   East polymer works",color=ink,fontsize=27,weight="bold")
txt(.93,"INSTALLATION RECORD     /     12 DEC 2026",grey,12,True)
txt(.83,"LIVE   /   Circuit 3",amber,23,True)
txt(.773,"The 37 m span to the process pole is installed.")
txt(.735,"Five new towers connect the site to the main grid.")
txt(.661,"01    CRUDE OIL",aqua,14,True)
legs=[read("leg-route"+str(n))["length"]/100 for n in (1,2)]
txt(.615,f"Node 444 → buffer B → inlet     {legs[0]:.1f} m + {legs[1]:.1f} m")
txt(.574,"Centreline rises from 12.32 to 19.75 m.",grey)
txt(.533,f"Both pipes and the inlet share network {check['pipes'][0]['network']}.",grey)
txt(.452,"02    PROCESS DESIGN",blue,14,True)
txt(.409,"P1–P4     120 m³/min crude → 80 plastic/min")
txt(.367,"RF           Residual fuel for two generators",grey)
txt(.325,"G1–G2     333 MW combined at design flow",grey)
txt(.250,"03    SAVE CHECK",ink,14,True)
txt(.205,"173 frame parts   /   103 process parts   /   3 riser parts",ink,13)
txt(.164,"Feed R3 first in lots of 100–200 plastic.",grey,13)
txt(.122,"Line A remains on its own circuit 12.",grey,13)
txt(.059,"Pivots only   •   North = −game Y   •   Z in world metres",grey,11)
cad.add_text("O2B  /  CIRCUIT 3  /  Pivots and field lines  /  North = -game Y  /  metres",height=1.3,dxfattribs={"layer":"NOTES"}).set_placement((1688,936,18))
doc.saveas(out/"O2B.dxf")
assert not ezdxf.readfile(out/"O2B.dxf").audit().errors
fig.savefig(out/"O2B.png",dpi=135)
