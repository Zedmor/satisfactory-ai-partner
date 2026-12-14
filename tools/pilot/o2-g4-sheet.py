"""G4 as-built general arrangement. Coordinates in game metres, north up."""
import json
from pathlib import Path
import ezdxf
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle, Circle

root=Path(__file__).resolve().parents[1]/"planner/runs/o2"
def read(name):
    return json.loads((root/"commission"/(name+".json")).read_text())
g=read("design/layout")
proof=read("design/as-built")
assert proof["crudeJoints"]==9 and proof["fuelJoints"]==2
out=root/"site-cad/O2-G4"
doc=ezdxf.new("R2010",setup=True)
doc.units=6
ms=doc.modelspace()
for name,c in [("DECK",8),("TANKS",4),("G4",3),("FIELD",30),("POWER",2),("TEXT",7)]:
    doc.layers.add(name,color=c)
bg,card,stroke,muted,white,mint,orange,blue="#0c1520","#142234","#31465b","#a9bcd1","#f1f6fc","#62e6c1","#ffba63","#7ebafa"
fig=plt.figure(figsize=(15,9),facecolor=bg)
ax=fig.add_axes([.055,.114,.475,.723],facecolor=card)
ax.set(xlim=(500,548),ylim=(158,202))
ax.set_aspect("equal")
ax.tick_params(colors=muted,labelsize=10)
ax.yaxis.set_major_formatter(lambda y,_:f"{-y:.0f}")
for s in ax.spines.values():s.set_color(stroke)
def text(x,y,label,size=12,c=white,bold=False):
    fig.text(x,y,label,fontsize=size,color=c,weight='bold' if bold else 'normal')
def label(x,y,t,h=.7,c=white,size=10):
    ms.add_text(t,height=h,dxfattribs={"layer":"TEXT"}).set_placement((x,y,136))
    ax.text(x,y,t,color=c,fontsize=size,ha="center",va="center",weight="bold")
def box(x,y,w,d,z,layer,line,fill):
    ms.add_lwpolyline([(x,y),(x+w,y),(x+w,y+d),(x,y+d)],close=True,dxfattribs={"layer":layer,"elevation":z})
    ax.add_patch(Rectangle((x,y),w,d,edgecolor=line,facecolor=fill,lw=1))
def link(points,layer,color):
    pts=[(x,-y,z) for x,y,z in points]
    ms.add_polyline3d(pts,dxfattribs={"layer":layer})
    ax.plot([p[0] for p in pts],[p[1] for p in pts],c=color,lw=2.6,marker='o',markersize=4)
for x,y,z in read("frame")["slab"]:
    if -y<=204:box(x-4,-y-4,8,8,z+.5,"DECK",stroke,card)
for x,y,z in read("process")["tanks"]:
    if -y<200:
        box(x-2,-y-2,4,4,z,"TANKS",blue,"#213958")
        label(x,-y,"F",.6,blue,9)
x,y,z=g["gen"]
box(x-10,-y-10,20,20,z,"G4",mint,"#123c40")
label(x,179,"G4  /  INSTALLED",.85,mint,12)
label(x,176.6,"333 MW",.75,white,13)
label(x,166.3,"20 × 20 m envelope",.7,muted)
link(g["power"],"POWER",orange)
link([g["inlet"],g["tie"]],"FIELD",mint)
ms.add_circle((506,173,136),.5,dxfattribs={"layer":"POWER"})
ax.add_patch(Circle((506,173),.5,color=orange))
label(506,170.4,"P1",.6,orange)
label(530,175.2,"8 m",.6,mint)
box(528,161,8,8,136,"POWER",orange,"#3c3021")
label(532,165,"B1",.75,orange)
label(540,166,"100 MWh",.55,orange,9)
for row in proof["links"]:
    link(row["points"],"POWER",orange)
label(519,195,"To process hall  ↑",.8,muted)
label(519,192.7,"Pump and process wired",.6,orange,9)
text(.052,.935,"HAMBURG    /    NORTH POLYMER WORKS                                         O2 – G4     •     INSTALLATION     /     02",12,mint,True)
text(.052,.868,"Local generation for the first plastic line",26,white,True)
text(.566,.788,"01   /   R2 and R3 at design load",15,mint,True)
text(.566,.746,"Computers need 56 plastic/min and boards need 80.",13)
text(.566,.710,"Line A supplies 80/min. Allow at least 56/min more.",13)
text(.566,.657,"02   /   Circuit 12    ·    1 Power Shard in G4",15,mint,True)
text(.566,.614,"Four refineries at 100% use 120 m³/min of crude.",12)
text(.566,.581,"40 m³/min residue → 26.67 m³/min fuel at 66.67%.",12)
text(.566,.548,"G4 at 133.33% uses the full design fuel output.",12)
text(.566,.503,"333.3 MW gross   /   177.6 MW process + pump   /   B1 100 MWh",11,orange,True)
evidence=read("design/production")
r=evidence["results"]
shipped=evidence["deliveries"]["totals"].get("Desc_Computer_C",0)
assert proof["switched"] and r["peakMW"]>=125 and r["sent"]>0
text(.566,.453,"03   /   Original startup    ·    "+r["asOf"][11:16]+" PST",15,mint,True)
for i,t in enumerate(["B1 started the isolated circuit. Crude reached O2.",
f'G4 peak {r["peakMW"]} MW    /    B1 charge {r["energy"]:.1f} MWh',
f'{r["plastic"]} plastic/min    /    {r["fuel"]} m³/min fuel',
f'{r["sent"]} plastic sent to R2    /    {shipped} computers sent']):
    text(.566,.409-i*.033,t,12)
text(.566,.251,"04   /   G4 stamp only",15,mint,True)
text(.566,.207,"15 motors   ·   15 encased beams   ·   30 copper sheets",12)
text(.566,.174,"50 rubber   ·   50 quickwire   ·   3 cable   ·   3 wire",12)
text(.566,.141,"1 concrete   ·   1 iron rod     /     Field connections extra",11,muted)
text(.059,.053,"PLAN   /   NORTH UP     •     WORLD X, Y IN METRES     •     DECK +136 m",10,muted,True)
text(.566,.053,"O2    /    B1 START VERIFIED    •    " + r["asOf"][:10] + "    /    SITE TEST",10,orange,True)
assert proof["ramp"]["shards"]==[0,1]
ms.add_text("G4 @ 133.33%  |  1 Power Shard  |  26.67 m3/min  |  Circuit 12 only",height=.8,dxfattribs={"layer":"TEXT"}).set_placement((501,157,136))
doc.saveas(out.with_suffix(".dxf"))
assert not ezdxf.readfile(out.with_suffix(".dxf")).audit().has_errors
fig.savefig(out.with_suffix(".png"),dpi=132)
plt.close(fig)

# Issued trend plate. Preserve actual sample spacing and distinguish nameplate
# targets from the observed output during a cold start.
from datetime import datetime
from matplotlib.dates import AutoDateLocator, DateFormatter
events=evidence["trace"]
times=[datetime.strptime(t["time"],"%H:%M:%S") for t in events]
assert times==sorted(times) and len(times)>1
fig=plt.figure(figsize=(15,9),facecolor=bg)
text(.05,.93,"HAMBURG    /    O2    +    G4                                      "+r["asOf"][:10]+"     •     PACIFIC TIME",13,mint,True)
text(.05,.858,"From crude oil to computers",29,white,True)
text(.05,.806,"Isolated start    /    "+times[0].strftime("%H:%M:%S")+" – "+times[-1].strftime("%H:%M:%S")+"     •     Dotted lines show design targets",13,muted)
for idx,(tag,unit,key,goal,color) in enumerate([
        ("Crude extraction","m³/min","oil",90,blue),("Plastic","items/min","plastic",60,mint),
        ("Fuel","m³/min","fuel",20,blue),("G4 generation","MW","mw",250,mint),
        ("B1 stored energy","MWh","mwh",None,orange),("R2 dispatch stock","computers","computerStock",None,white)]):
    x=.069+.305*(idx%3)
    y=.493-.32*(idx//3)
    values=[v[key] for v in events]
    text(x,y+.231,tag,14,white,True)
    text(x,y+.198,f"{values[-1]:.1f} {unit}",12,color)
    ax=fig.add_axes([x,y,.254,.178],facecolor=card)
    ax.plot(times,values,drawstyle="steps-post" if key in ("mw","computerStock") else "default",lw=1.8,color=color)
    if goal is not None:
        ax.axhline(goal,color=muted,ls=":",lw=1.4)
        ax.text(.98,goal,str(goal),ha="right",va="bottom",color=muted,transform=ax.get_yaxis_transform())
    ax.set_xlim(times[0],times[-1])
    ax.set_ylim(0,max(1,goal or 0,max(values))*1.21)
    ax.xaxis.set_major_locator(AutoDateLocator(minticks=3,maxticks=5))
    ax.xaxis.set_major_formatter(DateFormatter("%H:%M"))
    for s in ax.spines.values():s.set_color(stroke)
    ax.tick_params(colors=muted,labelsize=9)
    ax.grid(axis="y",color=stroke,alpha=.7)
text(.06,.077,f'O2 ST-102     →     {r["sent"]} plastic to R2     →     {shipped} computers dispatched     /     {r["r2"]} computers/min at last reading',15,mint,True)
text(.06,.038,'FRM production estimates and instantaneous power samples     •     Freight totals from pilot receipts     •     Stock excludes conveyors',11,muted)
fig.savefig(out.with_name("O2-startup.png"),dpi=132)
plt.close(fig)
