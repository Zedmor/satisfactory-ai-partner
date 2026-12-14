"""Issue N3 east stair plan and developed section from the builder manifest."""

import argparse
import json
from pathlib import Path

import ezdxf
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--installed", action="store_true")
installed = parser.parse_args().installed
root = Path(__file__).resolve().parents[1] / "planner/runs/n3/commission"
plan = json.loads(
    (root / ("stair-verified.json" if installed else "stair.json")).read_text()
)
scan = json.loads((root / "stair-scan.json").read_text())
assert plan["installed"] == installed and plan["sha"] == scan["sha"]
assert not any(r["hit"] for _, r in scan["air"] + scan["edges"])
assert plan["cost"] == {
    "Desc_IronPlate_C": 8,
    "Desc_IronRod_C": 16,
    "Desc_SteelPlate_C": 36,
}
anchor = [958, 874, 132, 0]
if installed:
    assert json.loads((root / "stair-placed.json").read_text())["pose"] == anchor
doc = ezdxf.new("R2010", setup=True)
doc.units = ezdxf.units.M
m = doc.modelspace()
palette = {
    "DECK": "#42637a",
    "STEEL": "#91acbd",
    "STAIR": "#5ce0c1",
    "NOTES": "#e1eff7",
    "LEVEL": "#ffc070",
}
for k, col in zip(palette, [5, 8, 4, 7, 30], strict=True):
    doc.layers.add(k, color=col)
fig = plt.figure(figsize=(16, 9), facecolor="#0c1926")
ax = fig.add_axes([0, 0, 1, 1])
ax.set(xlim=(0, 80), ylim=(0, 45))
ax.axis("off")


def label(x, y, s, size=14, k="NOTES"):
    ax.text(x, y, s, color=palette[k], size=size)
    m.add_text(s, height=size * 0.043, dxfattribs={"layer": k}).set_placement((x, y))


def line(v, k="STEEL", width=2):
    ax.plot(*zip(*v), color=palette[k], lw=width)
    m.add_lwpolyline(v, dxfattribs={"layer": k})


def block(x, y, w, h, k="DECK"):
    v = [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]
    m.add_lwpolyline(v, close=True, dxfattribs={"layer": k})
    ax.add_patch(Polygon(v, facecolor=palette[k], lw=1, edgecolor="#0c1926"))


label(
    4,
    41.5,
    "N3   /   COOLING SYSTEMS                                      A-02     /     "
    + ("AS BUILT" if installed else "FIELD REVIEW"),
    15,
    "LEVEL",
)
label(4, 38, "East gate to the P1 viaduct", 29)
label(
    4,
    35.7,
    "One metre per drawing unit     /     World coordinates in metres     /     North up in plan",
    13,
    "STEEL",
)
label(4, 32.5, "01    PLAN", 15, "LEVEL")
label(39, 32.5, "02    DEVELOPED SECTION", 15, "LEVEL")


# The plan is translated by (-941,895), with Y reflected.
def xy(p):
    return p[0] - 941, 895 - p[1]


block(4, 11, 3, 20)
block(11, 11, 22, 8)
for y in [11, 19]:
    line([(11, y), (33, y)])
line([(11, 11), (11, 19)])
for t in plan["path"]:
    x, y = xy(t["p"])
    block(x - 2, y - 2, 4, 4, "STAIR")
    if t["kind"] == "Stairs":
        for i in range(1, 8):
            line([(x - 2 + i / 2, y - 1.8), (x - 2 + i / 2, y + 1.8)], "DECK", 1)
line([(6, 27), (25, 27), (25, 12), (29, 12), (29, 15), (32, 15)], "LEVEL", 2.4)
line([(31.3, 15.45), (32, 15), (31.3, 14.55)], "LEVEL")
label(4, 30, "Gate   +136", 12)
label(18, 30, "Top landing   +148", 12)
label(13, 14, "Viaduct  +148", 12)
label(28, 21, "+150", 12)
label(4, 9, "E 948   S 868    →    E 966   S 882", 13)
# Section follows the centre of the path through the 90 degree turn.
block(39, 14, 3, 1)
block(68, 26, 8, 1)
block(67.9, 27, 0.2, 1, "STEEL")
block(70, 9, 4, 17)
line([(70.4, 15), (60, 26)], "STEEL", 3)
line(
    [
        (42, 14.45),
        (46, 14.45),
        (58, 26.45),
        (62, 26.45),
        (66, 28.45),
        (70, 28.45),
        (72.8, 27.05),
    ],
    "STEEL",
)
station = 42
for t in plan["path"]:
    z1 = t["entry"][2] - 121
    z2 = t["exit"][2] - 121
    if t["kind"] == "Stairs":
        for i in range(8):
            x = station + i / 2
            line(
                [(x, z1 + i / 2), (x, z1 + i / 2 + 0.5), (x + 0.5, z1 + i / 2 + 0.5)],
                "STAIR",
                1.6,
            )
    else:
        line([(station, z1), (station + 4, z2)], "STAIR", 2)
    station += 4
assert station == 74
label(39, 12, "+136", 13)
label(43, 23.7, "3 × 4 m rise", 13)
label(56, 28.4, "+148", 12)
label(66, 30, "+150", 12)
label(58, 17.2, "Pier brace", 12)
label(39, 9, "Walk 1 m beyond the ramp, then turn east.", 13)
line([(4, 7.4), (76, 7.4)], "DECK", 1)
label(
    4,
    5.2,
    "8 catwalk sections    /    19 steel members    /    8 plates    /    16 rods    /    36 steel beams",
    15,
)
label(
    4,
    3.3,
    "Game anchor 958, 874, 132    /    Yaw 0°    /    Builder origin 960, 874, 132    /    Check all 27 origins",
    13,
    "STEEL",
)
label(
    4,
    1.4,
    "Save "
    + plan["hash"][:12]
    + "     •     "
    + (
        "Installed. Do not place again."
        if installed
        else "Check the native preview before construction."
    ),
    12,
    "STEEL",
)
assert not doc.audit().errors
stem = "A-02-built" if installed else "A-02"
doc.saveas(root / (stem + ".dxf"))
assert not ezdxf.readfile(root / (stem + ".dxf")).audit().errors
fig.savefig(root / (stem + ".pdf"))
fig.savefig(root / (stem + ".png"), dpi=130)
