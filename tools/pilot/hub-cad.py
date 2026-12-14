"""HM-1 as-built directory. Game X east, game Y south. Modelspace metres."""
from pathlib import Path
from html import escape
import json
import ezdxf
from ezdxf.enums import TextEntityAlignment as Align

root = Path(__file__).resolve().parents[1] / "planner/runs/hm1-live/displays"
actual = json.loads((root / "as-built.json").read_text())
plan = json.loads((root / "displays.json").read_text())
doc = ezdxf.new("R2010", setup=True)
doc.units = ezdxf.units.M
space = doc.modelspace()
for layer, color in {"BIN": 4, "SIGN": 2, "FIN": 1, "EQUIPMENT": 3, "REFERENCE": 8, "TEXT": 7}.items():
    doc.layers.add(layer, color=color)
svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1480" height="1040" viewBox="0 0 1480 1040">',
       '<rect width="1480" height="1040" fill="#0b151f"/>',
       '<style>text{font-family:Arial,sans-serif;fill:#ddeaf4}.muted{fill:#8aa6bd}.amber{fill:#ffbb66}.blue{fill:#64d6ff}.green{fill:#72dfbe}</style>']


def label(x,y,text,size=16,style="",bold=False):
    svg.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{700 if bold else 400}" class="{style}">{escape(text)}</text>')


def rect(x,y,w,h,fill):
    svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" rx="2"/>')


def box(x,y,w,h,layer):
    space.add_lwpolyline([(x,y),(x+w,y),(x+w,y+h),(x,y+h)],close=True,dxfattribs={"layer":layer})


def note(x,y,s,h=.9):
    space.add_text(s,height=h,dxfattribs={"layer":"TEXT"}).set_placement((x,y),align=Align.MIDDLE_CENTER)


label(48,48,"HAMBURG     /     HM-1     +     STORAGE AND ACCESS",16,"blue",True)
label(48,95,"Warehouse directory",38,"",True)
label(48,126,"North is up. Enter at the south stairs. Each bay has two bins. The lights show the state of each aisle.",18,"muted")
label(1114,68,"AS BUILT     /     TEST",18,"green",True)
label(1114,99,actual["saved"][:16].replace("T"," ")+" UTC",18,"muted")
for level in [1,2]:
    dx=(level-1)*720
    ox=48+dx
    # Model-space plans separated by a 70 m east offset. Use -Y for north.
    cx=1012+(level-1)*70
    floor=136+12*level
    label(ox,185,f"L{level}     /     "+("Construction materials" if level==1 else "Components and supplies"),24,"",True)
    label(ox,212,f"Elevation {floor} m    /    CAD X offset +{(level-1)*70} m",15,"muted")
    box(cx-20,768,40,160,"REFERENCE")
    note(cx,934,f"HM-1   L{level}   +{floor}m    X offset +{(level-1)*70}m",1.5)
    note(cx,930,"NORTH   /   40 x 160 m")
    for d,side in enumerate("AB"):
        x=ox+d*360
        label(x,259,side+"    /    "+("WEST" if d==0 else "EAST"),17,"blue",True)
        for j in range(6):
            key=f"{level}{side}0{6-j}"
            bay=next(b for b in plan["bays"] if b["key"]==key)
            bins=[b for b in actual["rows"] if b["type"]=="bin" and b["key"]==key]
            assert len(bins)==2
            cy=300+j*86
            rect(x,cy-19,302,73,"#122735" if bay.get("target") else "#192430")
            label(x+13,cy+5,key,16,"amber",True)
            title=bay["item"].title() if bay["item"].isupper() else bay["item"]
            label(x+76,cy+5,title,15 if len(title)>21 else 16,"",True)
            label(x+13,cy+33,"Y "+" / ".join(str(b["xyz"][1]) for b in sorted(bins,key=lambda b:b["xyz"][1]))+" m",14,"muted")
            label(x+172,cy+33,("Target "+str(bay["target"])) if "target" in bay else "Reserved",14,"green" if "target" in bay else "muted")
            yc=-sum(b["xyz"][1] for b in bins)/2
            note(cx,yc-(1 if d else -1),key+" "+bay["short"],.66)
    for r in actual["rows"]:
        x,y,z=r["xyz"]
        if r["type"]=="lift":
            if level==1:
                space.add_circle((x,-y),1.3,dxfattribs={"layer":"EQUIPMENT"})
                note(x,-y+2,"LIFT  /  PASS WEST",.6)
            continue
        if not floor<=z<floor+12:continue
        x+=(level-1)*70
        y=-y
        if r["type"]=="bin":box(x-5.5,y-2.5,11,5,"BIN")
        if r["type"]=="lamp":space.add_circle((x,y),.3,dxfattribs={"layer":"FIN"})
        if r["type"]=="sign":
            if abs(r["yaw"])==90:box(x-.06,y-2,.12,4,"SIGN")
            else:box(x-2,y-.06,4,.12,"SIGN")
        if r["type"] in ("workshop","bench"):
            space.add_circle((x,y),.8,dxfattribs={"layer":"EQUIPMENT"})
            note(x,y+2,r["type"].upper())
    box(cx-12,760,12,8,"REFERENCE")
    note(cx-6,756,f"STAIRS   +{floor} m")
    label(ox,838,"SOUTH ENTRY     /     DIRECTORY",15,"amber",True)
    label(ox,868,"X 1020   Y -776     •     P1 supply board on reverse" if level==1 else "X 1014   Y -776     •     A01 reinforced plates, A03 plastic, B06 computers",17)
    east = "Overflow B01     /     " + "     •     ".join(
        b["key"][1:]+" "+b["item"] for b in sorted(plan["bays"],key=lambda b:b["key"])
        if b["key"] in ("2B02","2B03"))
    label(ox,899,"North end   /   Craft bench X 1005   •   Equipment workshop X 1019   /   Y -912" if level==1 else east,16,"muted")
    if level==2 and plan.get("orders"):
        names=" + ".join(order["label"] for order in plan["orders"])
        label(ox,927,f"East directory   /   {names} show missing quantities by bay.",15,"blue")
        note(cx+5,772,f"{names}  /  SHORT BY BAY",.65)
if actual.get("access"):
    doc.layers.add("RAILWALK", color=3)
    for tile in actual["access"]["path"]:
        x,y,z=tile["p"]
        box(x-2,-y-2,4,4,"RAILWALK")
        if tile["kind"] in ("Corner","Stairs","Ramp"):
            note(x,-y,str(z),.72)
    for p,q in actual["access"]["spans"]+actual["access"].get("steps",[]):
        if p[:2]==q[:2]:
            space.add_circle((p[0],-p[1]),.35,dxfattribs={"layer":"RAILWALK"})
        else:
            space.add_line((p[0],-p[1]),(q[0],-q[1]),dxfattribs={"layer":"RAILWALK"})
    box(1044,808,16,48,"REFERENCE")
    note(1052,846,"HM-1 FREIGHT")
    note(1052,843,"PLATFORM   +147 m")
    note(1026,745,"FROM LOWER STAIRS +136 m   /   OVER F1   /   DECK +146 m   /   PLATFORM +147 m")
    label(48,927,"Pass west of the lift at Y -784. Freight access starts at the bottom of the south stairs.",15,"blue")
rect(48,941,1382,1,"#314658")
label(48,982,"48 bins    /    42 assigned filters    /    90 sign faces    /    4 FIN indicators",19,"",True)
label(48,1012,"Green means target met. Amber means low. Red means empty, mixed or missing. Refill targets include working reserves. Project rows show research costs only.",15,"muted")
doc.set_modelspace_vport(210,center=(1047,840))
assert not doc.audit().errors
doc.saveas(root / "HM1.dxf")
assert not ezdxf.readfile(root/"HM1.dxf").audit().errors
(root/"HM1.svg").write_text("\n".join(svg+["</svg>"]))
