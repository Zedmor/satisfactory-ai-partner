"""Draw the propulsion service deck and N3 west approach from issued geometry."""

import argparse
import json
from collections import Counter
from pathlib import Path

import ezdxf
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

root = Path(__file__).resolve().parents[1] / "planner/runs/t1-propulsion/commission"


def read(key):
    return json.loads((root / ("pier-" + key + ".json")).read_text())


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--installed", action="store_true")
installed = parser.parse_args().installed
suffix = "-verified" if installed else ""
dock, link, test = map(read, ["Dock" + suffix, "Link" + suffix, "sweep"])
if installed:
    proof = read("profile")
    assert proof["sha"] == test["sha"]
    assert dock["status"] == link["status"] == "Installed"
    assert len(proof["air"]) == len(proof["support"]) == 448
    for (p, a), (q, b) in zip(proof["air"], proof["support"], strict=True):
        assert p[:2] == q[:2] and 1.14 <= p[2] - q[2] <= 1.51
        assert not a["hit"] and b["hit"]
assert test["sha"] == [dock["sha"], link["sha"]]
assert len(test["air"]) == 672 and not any(t["hit"] for p, t in test["air"])
for (x, y, z), result in test["steel"]:
    if not result["hit"]:
        continue
    assert result["kind"] == "AbstractInstanceManager"
    assert (x == 768 and 791 <= y <= 792 and z == 160.95) or (
        x == 828 and abs(y - 868) < 1.46 and z == 135.45
    )
assert dock["source"] == link["source"]
total = Counter(dock["cost"]) + Counter(link["cost"])
assert tuple(
    total["Desc_" + k + "_C"] for k in ["Cement", "IronPlate", "IronRod", "SteelPlate"]
) == (342, 156, 120, 193)
doc = ezdxf.new("R2010", setup=True)
doc.units = ezdxf.units.M
m = doc.modelspace()
fig = plt.figure(figsize=(16, 10), facecolor="#0d1925")
ax = fig.add_axes([0, 0, 1, 1])
ax.set(xlim=(0, 320), ylim=(0, 200))
ax.axis("off")
palette = {
    "DECK": "#40828b",
    "SUPPORT": "#fdbb5a",
    "PATH": "#52ddbd",
    "TERRAIN": "#7490a7",
    "EXISTING": "#334a61",
    "TEXT": "#eff4fa",
}
for k, col in zip(palette, [4, 30, 3, 8, 5, 7], strict=True):
    doc.layers.add(k, color=col)


def text(x, y, s, size=13, k="TEXT", bold=False):
    ax.text(x, y, s, size=size, color=palette[k], weight="bold" if bold else "normal")
    m.add_text(s, height=0.17 * size, dxfattribs={"layer": "TEXT"}).set_placement(
        (x, y)
    )


def line(pts, k, width=1.7):
    ax.plot(*zip(*pts), lw=width, color=palette[k])
    m.add_lwpolyline(pts, dxfattribs={"layer": k})


def box(x, y, w, h, k):
    ax.add_patch(
        Rectangle((x, y), w, h, facecolor=palette[k], edgecolor="#0d1925", lw=0.6)
    )
    m.add_lwpolyline(
        [(x, y), (x + w, y), (x + w, y + h), (x, y + h)],
        close=True,
        dxfattribs={"layer": k},
    )


def xy(p):
    return p[0] - 678, 898 - p[1]


def bearing(x, y):
    ax.add_patch(plt.Circle((x, y), 1.1, color=palette["SUPPORT"], zorder=4))
    m.add_circle((x, y), 1.1, dxfattribs={"layer": "SUPPORT"})


text(
    10,
    190,
    "PHASE 04    /    NORTH PROPULSION                                         A-03    /    "
    + ("AS BUILT" if installed else "FIELD REVIEW"),
    14,
    "SUPPORT",
    True,
)
text(10, 181, "T1 and T2 service deck", 24, "TEXT", True)
text(171, 181, "N3 west approach", 24, "TEXT", True)
for y, k, title in [(750, "T2", "Rocket assembly"), (816, "T1", "Turbo motors")]:
    x, v = xy([688, y + 24])
    box(x, v, 80, 48, "EXISTING")
    text(x + 4, v + 29, k + "    /    +160 m", 13, "SUPPORT", True)
    text(x + 4, v + 21, title, 16)
    gx, gy = xy([768, y - 20])
    line([(gx - 3, gy), (gx + 4, gy)], "PATH", 3)
line([(99, 176), (108, 176), (108, 149)], "TERRAIN")
text(111, 167, "80 × 16 m", 13)
text(111, 160, "service deck", 13)
text(111, 153, "+160 m", 13)
for q in dock["roots"]:
    x, y = xy(q["p"])
    if "Foundation" in q["kind"]:
        box(x - 4, y - 4, 8, 8, "DECK")
    if "Railing" in q["kind"]:
        horiz = abs(q["r"]["z"]) > 0.4
        d = 2 if horiz else 0
        line([(x - d, y - (2 - d)), (x + d, y + 2 - d)], "SUPPORT", 1)
for t in link["path"]:
    x, y = xy(t["p"])
    box(x - 2, y - 2, 4, 4, "PATH" if t["kind"] == "Stairs" else "DECK")
line(
    [xy(p) for p in [[782, 802], [782, 812], [790, 812], [790, 868], [828, 868]]],
    "PATH",
    1,
)
for record in [dock, link]:
    for pad in record["pads"]:
        bearing(*xy([pad["x"], pad["y"]]))
box(150, 22, 12, 13, "EXISTING")
text(127, 38, "N3   +136 m", 13)
text(10, 43, "PLAN     /     North up", 14, "SUPPORT", True)
text(10, 34, "Dots mark pier centres.", 13)
text(10, 27, "The two flights share a rest landing.", 13)
text(
    10,
    15,
    "Coordinates in game metres     /     X east, Y south     /     Z above datum",
    13,
    "TERRAIN",
)
text(
    171,
    164,
    "01    /    Developed section from the south end of the deck",
    14,
    "SUPPORT",
    True,
)


# Chainage in metres. Each 90 degree turn runs through the centre of its tile.
def station(x, y):
    if x == 782 and y <= 812:
        return y - 802
    if y == 812:
        return 10 + x - 782
    if x == 790:
        return 18 + y - 812
    return 74 + x - 790


def elev(p):
    return 175 + station(*p[:2]), p[2] - 10


points = []
for t in link["path"]:
    if not points:
        points.append(elev(t["entry"]))
    if t["kind"] == "Corner":
        points.append(elev(t["p"]))
    points.append(elev(t["exit"]))
line(points, "PATH", 2)
profile = []
for pad in link["pads"]:
    x = 175 + station(pad["x"], pad["y"])
    v = pad["lo"] - 10
    profile.append([x, v])
    line([(x, v), (x, pad["crown"] - 10)], "SUPPORT", 3)
    bearing(x, v)
line(profile, "TERRAIN")
text(171, 154, "+160", 12)
text(209, 143, "+148", 12)
text(269, 130, "+136", 12)
text(
    177, 100, "Ground line interpolated between surveyed pier locations", 12, "TERRAIN"
)
text(171, 88, "02    /    Bill of materials", 15, "SUPPORT", True)
for x, t in [
    (171, "Assembly"),
    (222, "Concrete"),
    (246, "Plates"),
    (267, "Rods"),
    (287, "Beams"),
]:
    text(x, 79, t)
for i, (name, c) in enumerate(
    [("Dock", dock["cost"]), ("Link", link["cost"]), ("Total", total)]
):
    y = 71 - i * 7
    text(171, y, name, 14, "TEXT", i == 2)
    for x, k in zip(
        [222, 246, 267, 287],
        ["Cement", "IronPlate", "IronRod", "SteelPlate"],
        strict=True,
    ):
        text(x, y, str(c["Desc_" + k + "_C"]), 14, "PATH", i == 2)
text(171, 45, "03    /    Construction limits", 15, "SUPPORT", True)
for i, s in enumerate(
    [
        "This deck provides access for people and freight handling.",
        "Existing dispatch continues to move cargo between docks.",
        "Dock anchor 776, 762, 120. Link anchor 803, 837, 112."
        if installed
        else "Check both native previews and the landing before placing.",
        "Verified 205 pieces in save " + dock["source"][:12] + ". Do not restamp."
        if installed
        else "The dock edge stays open until the link is installed.",
    ]
):
    text(171, 36 - i * 6, s)
assert not doc.audit().errors
stem = "A-03-built" if installed else "A-03"
doc.saveas(root / (stem + ".dxf"))
assert not ezdxf.readfile(root / (stem + ".dxf")).audit().errors
fig.savefig(root / (stem + ".pdf"))
fig.savefig(root / (stem + ".png"), dpi=130)
