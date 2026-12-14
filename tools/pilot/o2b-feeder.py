"""Draw the saved east feeder, in world metres with north = -game Y."""
from pathlib import Path
import json
import ezdxf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[1] / "planner/runs/o2b"
check = json.loads((root / "commission/installation-check.json").read_text())
route = check["trunk"]
out = root / "site-cad"
doc = ezdxf.new("R2010", setup=True, units=ezdxf.units.M)
cad = doc.modelspace()
fig = plt.figure(figsize=(16, 9), facecolor="#0d1d2b")
ink, grey, aqua, amber = "#f0f7fb", "#acc1d1", "#60ebcb", "#ffd074"
fig.text(.06,.915,"O2B   /   Main grid feeder",color=ink,size=25,weight="bold")
fig.text(.66,.922,"INSTALLED    •    CIRCUIT 3    /    EAST",color=aqua,size=14,weight="bold")
fig.text(.06,.854,f"{route['length']:.1f} m across six spans    /    5 towers    /    100 Wire   +   100 Steel Beams   +   50 Concrete   +   {route['cable']} Cable",color=grey,size=15)
plan = fig.add_axes([.063,.545,.89,.244],facecolor="#12293b")
side = fig.add_axes([.063,.163,.89,.286],facecolor="#12293b")
for name,color in [("POWER",2),("TOWER",4),("NOTES",7)]:
    doc.layers.add(name,color=color)
for ax,ylabel in [(plan,"North (m)"),(side,"Elevation (m)")]:
    ax.set(xlim=(1034,1718),ylabel=ylabel)
    ax.yaxis.label.set_color(grey)
    ax.grid(alpha=.14)
    ax.tick_params(colors=grey)
side.set_xlabel("World X (m east)", color=grey)
side.set_ylim(0,213)
plan.set_ylim(945,835)
plan.invert_yaxis()
for i,span in enumerate(route["lines"]):
    a,b=span['xyz']
    cad.add_polyline3d([(x,-y,z) for x,y,z in (a,b)],dxfattribs={"layer":"POWER"})
    for ax,k,sign in [(plan,1,-1),(side,2,1)]:
        ax.plot([a[0],b[0]],[a[k]*sign,b[k]*sign],color=amber,lw=2)
    side.text((a[0]+b[0])/2,(a[2]+b[2])/2+12, f"{span['length']:.0f} m",color=amber,size=10,ha="center")
for i,name in enumerate(["Grid","T1","T2","T3","T4","T5","Plant"]):
    if 0<i<6:
        p = json.loads((root/f"commission/trunk-T{i}.json").read_text())["result"]["position_cm"]
        x,y,z = [p[k]/100 for k in "xyz"]
        top = z+27.7
        cad.add_line((x,-y,z),(x,-y,top),dxfattribs={"layer":"TOWER"})
        side.plot([x,x],[z,top],color=aqua,lw=4)
    else:
        x,y,top = route['lines'][0 if not i else -1]['xyz'][0 if not i else 1]
    cad.add_text(name,height=3,dxfattribs={"layer":"NOTES"}).set_placement((x,-y+4,top))
    plan.scatter(x,-y,s=65,c=aqua,zorder=4)
    plan.text(x,-y+6,name,color=ink,ha="center",weight="bold")
    side.text(x,top+24 if i not in (0,6) else top+32,name,color=ink,ha="center",weight="bold")
fig.text(.06,.045,"Verified socket pairs   /   Straight chords omit cable sag. Profile shows installed towers and terminal elevations only.",color=grey,size=13)
doc.saveas(out/"O2B-feeder.dxf")
assert not ezdxf.readfile(out/"O2B-feeder.dxf").audit().errors
fig.savefig(out/"O2B-feeder.png",dpi=135)
