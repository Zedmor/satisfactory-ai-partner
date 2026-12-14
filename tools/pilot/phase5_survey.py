"""Derive the Phase 5 survey plate and layered world-metre DXF from the local viewer."""

import argparse
import json
from pathlib import Path

import ezdxf
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import LineCollection

from terrain_route import NORTH_M, SPAN_M, WEST_M, cache_path

ROOT = Path(__file__).resolve().parents[1] / "planner/runs/phase5"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("world", type=Path)
args = parser.parse_args()
world = json.loads(args.world.read_bytes())
assert world["meta"]["session"] == "test"
with np.load(cache_path(), allow_pickle=False) as cache:
    heights = cache["height"]
assert heights.shape == (2048, 2048)
cell = SPAN_M / len(heights)
doc = ezdxf.new("R2010", setup=True)
doc.units = 6
ms = doc.modelspace()
for name, color in [
    ("RAIL", 5),
    ("BELT", 8),
    ("PIPE", 4),
    ("PLANT", 9),
    ("RESOURCE", 3),
    ("HOLD", 30),
    ("LABEL", 7),
]:
    doc.layers.add(name, color=color)


def cad(p):
    x, y, z = p
    return float(x), float(-y), float(z)


ink = "#0c3045"
blue = "#0965b1"
green = "#006d5c"
rust = "#aa4009"
paper = "#f8fafb"
fig = plt.figure(figsize=(16, 10), facecolor=paper)


def text(x, y, t, size=12, color=ink, bold=False):
    fig.text(
        x,
        y,
        t,
        size=size,
        weight="bold" if bold else "normal",
        color=color,
        va="top",
        linespacing=1.5,
    )


def pane(rect, xlim, ylim):
    ax = fig.add_axes(rect)
    xs = WEST_M + cell * (np.arange(2048) + 0.5)
    ys = NORTH_M + cell * (np.arange(2048) + 0.5)
    mx = (xs > xlim[0] - cell) & (xs < xlim[1] + cell)
    my = (ys > ylim[0] - cell) & (ys < ylim[1] + cell)
    vals = heights[np.ix_(my, mx)]
    ax.contourf(
        xs[mx],
        ys[my],
        vals,
        levels=np.arange(-40, 321, 20),
        cmap="YlGn",
        alpha=0.30,
        extend="both",
    )
    contours = ax.contour(
        xs[mx],
        ys[my],
        vals,
        levels=np.arange(-40, 321, 20),
        linewidths=0.55,
        colors="#aab9a6",
    )
    ax.clabel(contours, fontsize=7, fmt="%d")
    ax.set(xlim=xlim, ylim=ylim[::-1], aspect="equal")
    ax.tick_params(labelsize=9, colors=ink)
    ax.spines[:].set_color("#9eafb7")

    def inside(p):
        return xlim[0] <= p[0] <= xlim[1] and ylim[0] <= p[1] <= ylim[1]

    for name, layer, color, width in [
        ("belts", "BELT", "#627982", 0.65),
        ("pipes", "PIPE", "#329ba6", 0.8),
        ("rails", "RAIL", blue, 2),
    ]:
        lines = [
            (a, b)
            for a, b in np.array(world["lines"][name]).reshape(-1, 2, 3)
            if inside(a) or inside(b)
        ]
        for a, b in lines:
            ms.add_line(cad(a), cad(b), dxfattribs={"layer": layer})
        ax.add_collection(
            LineCollection(
                [(a[:2], b[:2]) for a, b in lines], colors=color, linewidths=width
            )
        )
    for machine in world["prod"]["machines"]:
        p = machine["top"]
        if inside(p):
            ms.add_point(cad(p), dxfattribs={"layer": "PLANT"})
            ax.scatter(*p[:2], color=ink, s=12, marker="s")
    return ax


def tag(ax, p, t, offset, c):
    ax.annotate(
        t,
        xy=p[:2],
        xytext=offset,
        textcoords="offset points",
        fontsize=10,
        color=c,
        weight="bold",
        bbox={"boxstyle": "round,pad=.3", "fc": paper, "ec": "none", "alpha": 0.95},
        arrowprops={"arrowstyle": "-", "color": c, "lw": 1.1},
    )
    ms.add_text(t, height=2, dxfattribs={"layer": "LABEL"}).set_placement(
        cad([p[0] + 3, p[1] - 2, p[2]])
    )


def mark(ax, resource, xy, purity, used, t, offset, hold=False):
    (node,) = [
        n
        for n in world["nodes"]
        if n["item"] == resource and np.linalg.norm(np.subtract(n["at"][:2], xy)) < 2
    ]
    assert node["used"] == used and node["purity"] == purity
    p = node["at"]
    x, y, z = p
    terrain = float(heights[int((y - NORTH_M) / cell), int((x - WEST_M) / cell)])
    color = rust if hold else green
    tag(ax, p, t, offset, color)
    ax.scatter(x, y, s=92, fc=color, ec=paper, lw=1.5, zorder=6)
    ms.add_circle(cad(p), 4, dxfattribs={"layer": "HOLD" if hold else "RESOURCE"})
    print(t, p, "raster", round(terrain, 2))
    return terrain - z


text(0.05, 0.965, "Phase 5    /    Eastern supply survey", 24, ink, True)
text(0.76, 0.95, "L2    •    FIELD STUDY    /    01", 13, green, True)
text(0.05, 0.875, "01    ALUMINUM WORKS   /   SAM AND BAUXITE", 15, green, True)
p = pane([0.05, 0.46, 0.53, 0.38], (1010, 1710), (445, 780))
mark(p, "Bauxite", (1060, 505), "normal", True, "633   In service", (-21, -36))
mark(p, "Bauxite", (1169, 515), "pure", False, "634   Survey", (-26, 23))
a = mark(p, "SAM", (1191, 713), "impure", False, "SAM   Surface candidate", (-55, -25))
b = mark(p, "SAM", (1629, 654), "pure", False, "SAM   Hold", (-58, 28), True)
assert abs(a) < 5 and b > 90
(station,) = [
    pt[:3]
    for group in world["groups"]
    if group["key"] == "Build_TrainStation_C#0"
    for pt in np.array(group["inst"]).reshape(-1, 7)
    if np.linalg.norm(pt[:2] - [1312, 584]) < 2
]
tag(p, station, "L2   Railhead", (12, -31), blue)
tag(p, [1275.5, 536, 164.2], "P1   Refining", (38, 26), ink)
text(0.61, 0.82, "120 SAM/min from one Mk.3", 18, ink, True)
text(
    0.61,
    0.76,
    "Survey 1191, 713 at +187 m. The impure node\nmeets demand with the unlocked Mk.3 miner.\nCheck access and the transfer to the L2 railhead.",
    13,
)
text(
    0.61,
    0.625,
    f"The pure node at 1629, 654 lies {b:.0f} m below the\nterrain model. Check underground access first.\nKeep the P1 radiation restriction in force.",
    13,
    rust,
)
text(0.05, 0.401, "02    COPPER   /   EXISTING MINE SITES", 15, green, True)
p = pane([0.05, 0.088, 0.53, 0.28], (1240, 1740), (-120, 174))
mark(p, "Copper Ore", (1499, 47), "pure", True, "515   Upgrade", (-74, -26))
mark(p, "Copper Ore", (1526, 52), "pure", True, "513   Retain", (33, 12))
mark(p, "Copper Ore", (1577, 149), "pure", True, "514   Upgrade", (22, 12))
tag(p, [1416, 148, 176], "C8", (-26, 15), ink)
tag(p, [1451, 54, 176], "C6   Powder", (-98, 17), ink)
text(0.61, 0.364, "110 powder/min with local ore", 18, ink, True)
text(
    0.61,
    0.308,
    "514    480 ore → two 240/min banks → 80 powder\n515    300 ore → 120 to C5, 180 for 30 powder\n513    Keep W1 supplied. Prove both new splits.",
    12.5,
)
text(
    0.61,
    0.182,
    "Upgrade the mine outlets before raising clocks.\nReserve the distant rail branch for measured demand.",
    12.5,
    green,
)
text(
    0.05,
    0.037,
    "World metres   /   X east, Y south   •   20 m contours from terrain model   •   Saved rails in blue, belts in grey, pipes in teal   •   DXF Y north   •   Survey only",
    10,
)
dest = ROOT / "site-cad"
dest.mkdir(exist_ok=True, parents=True)
doc.saveas(dest / "Eastern-survey.dxf")
check = ezdxf.readfile(dest / "Eastern-survey.dxf")
assert not check.audit().has_errors
assert len(check.modelspace().query("CIRCLE")) == 7
fig.savefig(dest / "Eastern-survey.png", dpi=135)
plt.close(fig)
