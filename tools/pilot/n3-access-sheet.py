"""Service viaduct at P1 / N3 from the issued world-metre plan and collision survey."""
from pathlib import Path
import json
import ezdxf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
root=Path(__file__).resolve().parents[1]/"planner/runs/n3"
cad=root/"site-cad"
read=lambda k: json.loads((root/"commission"/(k+".json")).read_text())
south,west=[read("viaduct-"+k) for k in ["South","West"]]
parts=[south,west]
cells=south["deck"]+west["deck"]
supports=south["supports"]+west["supports"]
assert len(cells)==82 and len(supports)==24
soil=read("access-center")
assert len(soil)==5*len(cells)
for plan in parts:
    assert read("placed-"+plan["name"])["charged"]==plan["cost"]
doc=ezdxf.new("R2010",setup=True)
doc.units=6
m=doc.modelspace()
for layer,color in [("DECK",4),("PARAPET",7),("PIER",5),("FRAME",8),("SURVEY",2),("CLOSED",1),("GALLERY",30)]:
    doc.layers.add(layer,color=color)
def poly(pts,layer):
    m.add_polyline3d([(x,-y,z)for x,y,z in pts],dxfattribs={"layer":layer})
def box(x,y,z,s,h,layer):
    corners=[(x+a*s,y+b*s)for a,b in [(-1,-1),(-1,1),(1,1),(1,-1),(-1,-1)]]
    for t in (z,z+h):poly([(u,v,t)for u,v in corners],layer)
    for u,v in corners[:-1]:poly([(u,v,z),(u,v,z+h)],layer)
bg,ink,blue,green,gold,gray="#081724","#F0F7FF","#68B8FF","#4CDCC2","#FFBC64","#ACBFD2"
fig=plt.figure(figsize=(15,9),facecolor=bg)
def note(x,y,s,size=13,color=ink):fig.text(x,y,s,color=color,size=size,weight="bold")
note(.055,.923,"P1  /  N3     Service viaduct",26)
note(.055,.873,"INSTALLATION DRAWING     •     WORLD METRES     •     NORTH UP     •     DECK +148 m",13,gray)
ax=fig.add_axes([.06,.371,.57,.451],facecolor="#112538",xlim=(790,1400),ylim=(929,568),aspect="equal")
ax.tick_params(colors=gray)
ax.grid(color="#3A5167",alpha=.5)
for plan,col in zip(parts,[green,blue]):
    for x,y in plan["deck"]:
        box(x,y,147,4,1,"DECK")
        ax.add_patch(Rectangle((x-4,y-4),8,8,color=col))
    for x,y,z in plan["sides"]:
        dx,dy=(4,0) if any(abs(x-u)<.1 and abs(y-v)==4 for u,v in cells) else (0,4)
        poly([(x-dx,y-dy,z),(x+dx,y+dy,z),(x+dx,y+dy,z+1),(x-dx,y-dy,z+1),(x-dx,y-dy,z)],"PARAPET")
    for beam in plan["members"]:poly([beam["p"],beam["q"]],"FRAME")
for p in supports:
    box(p["x"],p["y"],p["bottom"],2,146.5-p["bottom"],"PIER")
    ax.scatter(p["x"],p["y"],s=8,color=bg,zorder=4)
cover=read("gallery")
assert read("gallery-placed")["charged"]==cover["cost"]
for x,y in cover["cells"]:
    box(x,y,153,4,1,"GALLERY")
    ax.add_patch(Rectangle((x-4,y-4),8,8,color=gold,alpha=.7))
for panel in cover["walls"]:
    x,y,z=panel["loc"]
    dx,dy=(4,0) if abs(panel["angle"])==90 else (0,4)
    poly([(x-dx,y-dy,z),(x+dx,y+dy,z),(x+dx,y+dy,z+4),
          (x-dx,y-dy,z+4),(x-dx,y-dy,z)],"GALLERY")
ax.plot([1308,1308],[790,880],color="#ff7366",lw=5,zorder=6)
ax.scatter([1308],[819.18],s=80,marker="x",color=ink,zorder=7)
ax.text(1048,814,"CLOSED   /   Y790–880",color="#ff9484",weight="bold",size=13)
poly([(1308,790,148),(1308,880,148)],"CLOSED")
m.add_text("CLOSED  /  no crossing at Y819",height=4,dxfattribs={"layer":"CLOSED"}).set_placement((1170,-820,148))
for x,y,z,k,_ in soil:
    if k in ["LandscapeStreamingProxy","FGCliffActor"]:m.add_point((x,-y,z),dxfattribs={"layer":"SURVEY"})
ax.add_patch(Rectangle((828,864),120,40,color=ink,alpha=.16))
for x,y,label,c in [(836,889,"N3   +136",ink),(1185,611,"P1    SW rail",gold),(1079,689,"South   /   37 tiles",green),(1055,860,"West   /   45 tiles",blue),(956,910,"End   /   X956",gold)]:
    ax.text(x,y,label,weight="bold",color=c,size=12)
for y,title,rows,col in [
 (.77,"01    Crossing closed",["Fatal fall near X1308, Y819.","184 m gallery awaits a walk test."],"#ff9484"),
 (.595,"02    West span isolated",["Deck ends above N3 at X956.","The 12 m descent is still pending."],blue),
 (.42,"03    Field receipts",["810 parts   •   1,859 Concrete","620 Steel Beams   •   528 Iron Plates"],gold)]:
    note(.65,y,title,17,col)
    for j,s in enumerate(rows):note(.65,y-.041-j*.033,s,12,gray)
ax=fig.add_axes([.075,.092,.87,.183],facecolor="#112538",xlim=(-4,652),ylim=(75,157))
ax.tick_params(colors=gray)
ax.grid(axis="y",color="#3A5167",alpha=.5)
ax.set_xlabel("Distance along deck from first tile centre (m)",color=gray,labelpad=5)
for i in range(len(cells)):
    for x,y,z,k,_ in soil[5*i:5*i+5]:
        if k in ["LandscapeStreamingProxy","FGCliffActor"]:ax.plot(8*i,z,".",ms=4,color=gold)
for p in supports:ax.vlines(p["i"]*8,p["bottom"],146.5,color=gray,lw=3)
ax.plot([-4,292],[148,148],lw=3,c=green)
ax.plot([292,652],[148,148],lw=3,c=blue)
note(.075,.295,"ELEVATION     /     24 piers above sampled ground and cliff levels",12)
fig.savefig(cad/"N3-access.png",dpi=135)
doc.saveas(cad/"N3-access.dxf")
assert not ezdxf.readfile(cad/"N3-access.dxf").audit().errors
