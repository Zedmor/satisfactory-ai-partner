"""Issue the P1 support sheet from the same schedules as the accepted structure."""
from pathlib import Path
import json
import ezdxf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

runs = Path(__file__).resolve().parents[1]/"planner/runs"
frame = json.loads((runs/"l2-live/frame.json").read_text())
saved = json.loads((runs/"l2-live/p1-installed.json").read_text())
assert any(t["name"]==frame["name"] and t["cost"]==frame["cost"] and t["objects"]==132 for t in saved["stamps"])
out = runs/"p1/site-cad"
doc = ezdxf.new("R2018", setup=True)
doc.units = 6
space = doc.modelspace()
ink="#17344a"
steel="#377a9a"
orange="#bb511c"
gray="#687d8a"
for layer,color in [("COL",5),("PAD",8),("TIE",3),("CAP",4),("BRACE",1),("DATUM",2)]:
    doc.layers.add(layer,color=color)
def cad(p):
    return (p[0],-p[1],p[2])
def line(a,b,layer):
    space.add_line(cad(a),cad(b),dxfattribs={"layer":layer})
fig,(plan,elev) = plt.subplots(2,1,figsize=(16,10),dpi=145)
fig.subplots_adjust(left=.07,right=.95,top=.83,bottom=.12,hspace=.52)
fig.text(.07,.945,"HAMBURG     /     P1 ALUMINUM WORKS                                      STRUCTURES    ·    S-01",color=steel,weight="bold",fontsize=12)
fig.text(.07,.889,"Process hall    /    Piers and steelwork",fontsize=25,color=ink,weight="bold")
fig.text(.95,.90,"AS BUILT     ·     GAME METRES",ha="right",color=orange,fontsize=11,weight="bold")
for ax in [plan,elev]:
    ax.set_xlim(1244,1436)
    ax.set_xticks(range(1252,1430,16))
    ax.xaxis.set_tick_params(labelsize=9)
    ax.tick_params(axis="both",colors=gray,length=0,pad=6)
    ax.set_axisbelow(True)
    ax.grid(True,color="#e6ecf0")
    for spine in ax.spines.values(): spine.set_visible(False)
plan.set_ylim(561,510)
plan.set_yticks([516,520,536,552,556])
plan.set_title("01     Plan     /     North up     ·     X east, Y south     ·     Values inside pads are surveyed ground elevations",color=ink,loc="left",pad=14,weight="bold")
plan.add_patch(Rectangle((1248,516),184,40,edgecolor=ink,facecolor="none",lw=1.4))
elev.set_title("02     South elevation     /     Y 552     ·     X east, Z up     ·     Deck underside +131 m",color=ink,loc="left",pad=14,weight="bold")
elev.set_ylim(88,137)
elev.set_yticks([90,100,110,120,132])
elev.add_patch(Rectangle((1248,131),184,1,color=ink))
for pad in frame["pads"]:
    x,y,z=pad["center"]
    clr=orange if y==518.5 else steel
    plan.add_patch(Rectangle((x-4,y-4),8,8,facecolor="#f5f8fa",edgecolor=clr,zorder=3))
    plan.text(x,y,f"{pad['ground']:.1f}",ha="center",va="center",fontsize=8,color=ink,zorder=4)
    if y==552:
        elev.add_patch(Rectangle((x-4,z-2),8,4,facecolor="#cfdae0",edgecolor=ink))
        elev.plot(x,pad["ground"],"o",color=orange,ms=4)
    for a in (-4,4):
        for b in (-4,4):
            line((x+a,y+b,z-2),(x+a,y+b,z+2),"PAD")
            for h in (z-2,z+2):
                line((x+a,y+b,h),(x-a,y+b,h) if a==b else (x+a,y-b,h),"PAD")
for member in frame["members"]:
    a,b,role=member["p"],member["q"],member["role"]
    line(a,b,"COL" if role=="column" else role.upper())
    if role in ("tie","cap"):
        plan.plot([a[0],b[0]],[a[1],b[1]],color=steel,lw=2)
    if a[1]==b[1]==552:
        elev.plot([a[0],b[0]],[a[2],b[2]],color=steel if role=="column" else ink,lw=2.3 if role=="column" else 1.5)
fig.text(.07,.063,"Orange outlines show the three pads shifted 1.5 m north. Orange dots indicate measured ground contact. The elevation shows only the south row.",fontsize=11,color=ink)
fig.text(.07,.029,"36 pads    /    96 steel members    /    180 concrete    /    563 steel beams                     DXF coordinates use X east, Y north, Z up.",fontsize=10,color=gray)
fig.savefig(out/"P1-supports.png")
assert not doc.audit().errors
doc.saveas(out/"P1-supports.dxf")
