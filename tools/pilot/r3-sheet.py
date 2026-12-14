"""Plot assembly positions, supports, access and installed power in world metres."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import ezdxf
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

root = Path(__file__).resolve().parents[1] / "planner/runs/r3"
f = json.loads((root / "field.json").read_text())
kit = json.loads((root / "commission/works.json").read_text())
report = json.loads((root / "commission/r3-asbuilt.json").read_text())
assert report["checks"][0]["count"] == kit["entities"] == 488
f.update(
    blocks=[{"a": b["p"], "b": b["q"], "role": b["role"]} for b in kit["members"]],
    route=kit["route"],
    gates=[[792, -700, 176]],
    date=report["saved"],
)
dest = root / "site-cad"
dest.mkdir(exist_ok=True)
doc = ezdxf.new("R2010", setup=True)
doc.units = 6
ms = doc.modelspace()
for i, name in enumerate(
    (
        "frame",
        "rack",
        "stair",
        "landing",
        "power",
        "base",
        "process",
        "storage",
        "gates",
        "existing",
        "louver",
        "bracket",
    )
):
    doc.layers.add(name, color=[8, 4, 3, 3, 2, 5, 30, 6, 1, 9, 4, 3][i])


def path(role, pts):
    ms.add_polyline3d([(x, -y, z) for x, y, z in pts], dxfattribs={"layer": role})


def note(role, at, label, size=1):
    x, y, z = at
    ms.add_text(label, height=size, dxfattribs={"layer": role}).set_placement(
        (x, -y, z)
    )


def outline(role, x, y, z, w, h):
    path(role, [(x, y, z), (x + w, y, z), (x + w, y + h, z), (x, y + h, z), (x, y, z)])


navy, white, grey = "#0a1626", "#f0f6ff", "#97b2cc"
blue, mint, gold, violet = "#56beff", "#53e6bf", "#ffbd63", "#c5abff"
fig = plt.figure(figsize=(16, 10), facecolor=navy)


def txt(x, y, s, c=white, n=12, b=False):
    fig.text(x, y, s, color=c, fontsize=n, weight="bold" if b else "normal")


txt(
    0.05,
    0.935,
    "HAMBURG    /    ELECTRONICS                                          PHASE 4      •      AS BUILT",
    blue,
    13,
    True,
)
txt(0.05, 0.875, "R3    Circuit board hall", white, 32, True)
txt(0.71, 0.883, "20  boards / min", mint, 24, True)
txt(
    0.05,
    0.828,
    "01    ROOF PLAN      /      North up     •     World metres     •     Floor +176 m     •     80 × 32 m",
    grey,
)
ax = fig.add_axes([0.05, 0.458, 0.90, 0.35])
ax.axis("off")
ax.set_aspect("equal")
ax.set_xlim(676, 812)
ax.set_ylim(660, 708)


def rect(x, y, w, h, fill, edge):
    ax.add_patch(Rectangle((x, -y - h), w, h, fc=fill, ec=edge, lw=1.4))


def label(x, y, s, c=white, n=10):
    ax.text(x, -y, s, ha="center", va="center", color=c, fontsize=n, weight="bold")


rect(688, -704, 104, 40, "#172939", "#3c576e")
rect(792, -704, 16, 40, "#152634", "#3c576e")
outline("existing", 688, -704, 171, 104, 40)
outline("existing", 792, -704, 158, 16, 40)
for x in (712, 752):
    rect(x, -704, 40, 32, "#13344c", blue)
    outline("base", x, -704, 176, 40, 32)
    note("base", (x + 2, -674, 176), "R3  FLOOR +176")
for d in f["blocks"]:
    a, b, role = d["a"], d["b"], d["role"]
    path(role, [a, b])
    if role in ("stair", "landing"):
        ax.plot([a[0], b[0]], [-a[1], -b[1]], c=mint, lw=7, alpha=0.7)
# Cross the paired landing panels at the turn and enter the east gate.
ax.plot([798, 802], [676, 676], c=mint, lw=6, alpha=0.7)
ax.plot([796, 798], [700, 700], c=mint, lw=6, alpha=0.7)
for idx, pt in enumerate(f["gates"]):
    x, y, z = pt
    ax.scatter(x, -y, marker="s", c=mint if x == 792 else gold, s=56, zorder=5)
    note("gates", pt, "ACCESS" if x == 792 else "GUARD", 0.7)
for role, pts, prefix, color in [
    ("process", [t["at"] for t in f["machines"]], "AS", gold),
    ("storage", f["bins"], "ST", violet),
]:
    for i, (x, y, z) in enumerate(pts, 101):
        tag = f"{prefix}-{i}"
        label(x, y + 3, tag, color, 9)
        ax.scatter(x, -y, s=140, marker="s" if prefix == "ST" else "o", color=color)
        ms.add_point((x, -y, z), dxfattribs={"layer": role})
        note(role, (x - 2, y + 2, z), tag, 0.9)
route = f["route"]
path("power", route)
outline("power", 680, -680, 158, 8, 8)
rect(680, -680, 8, 8, "#263243", gold)
for i, (x, y, z) in enumerate(route):
    note("power", (x, y, z), f"P{i} +{z:g}", 0.8)
ax.plot(
    [v[0] for v in route], [-v[1] for v in route], c=gold, ls="--", lw=2, marker="o"
)
label(699, -696, "R2  /  +171", grey)
label(699, -690, "West feeder", gold)
label(733, -697, "3 × 88.89%", gold)
label(776, -698, "Dock buffers", violet)
label(800, -669, "East stair", mint)
label(744, -667, "Existing roof below    /    entrance at east stair", grey)
label(683, -700, "N ↑", blue, 13)
note(
    "base",
    (688, -709, 176),
    "R3 / AS BUILT    X EAST   -Y NORTH    Z UP    METRES",
    1.6,
)
txt(0.05, 0.424, "02    SECTION     /     Looking north", blue, 13, True)
sec = fig.add_axes([0.05, 0.185, 0.51, 0.212])
sec.axis("off")
sec.set_xlim(700, 813)
sec.set_ylim(154, 193)
for z, x, x1, c, label0 in [
    (158, 708, 806, grey, "+158   E1 terrace"),
    (171, 708, 792, grey, "+171   R2 roof"),
    (176, 712, 792, mint, "+176   R3 floor"),
    (188, 712, 792, blue, "+188   Roof base"),
]:
    sec.plot([x, x1], [z, z], lw=2, c=c)
    sec.text(x + 1, z + 1 if z != 171 else z - 3, label0, c=c, fontsize=10)
for block in f["blocks"]:
    a, b, role = block["a"], block["b"], block["role"]
    if role in ("stair", "landing", "frame"):
        sec.plot(
            [a[0], b[0]], [a[2], b[2]], lw=1.2, c=mint if role != "frame" else grey
        )
sec.text(748, 181, "R3   /   2 × 40 m bays", color=white, fontsize=13)
sec.text(745, 164, "R2   /   existing computers", color=grey, fontsize=11)
txt(0.60, 0.424, "03    OPERATING LIMITS", blue, 13, True)
txt(0.60, 0.375, "80 plastic  +  40 copper sheets / min", white, 15, True)
txt(0.60, 0.338, "Buffered supply from O2 and HM-1.", grey)
txt(0.60, 0.298, "Allow 50.65 MW including 25% margin.", grey)
txt(0.60, 0.258, "Walk the east stair before routine use.", grey)
txt(0.60, 0.209, "Reserves at pickup", gold, 13, True)
txt(0.60, 0.174, "1,400 plastic   •   3,000 copper sheets", white)
txt(
    0.05,
    0.102,
    "04    INSTALLED     /     488 parts   •   2 bearing frames   •   east stair   •   west shelf   •   3 power spans",
    mint,
    14,
    True,
)
txt(
    0.05,
    0.052,
    "R3–01     /     Equipment symbols mark centres     •     Dashed line shows connected power     •     Save "
    + f["date"][:16].replace("T", " ")
    + " UTC",
    grey,
    11,
)
fig.savefig(dest / "R3.png", dpi=145)
doc.saveas(dest / "R3.dxf")
assert not ezdxf.readfile(dest / "R3.dxf").audit().errors
