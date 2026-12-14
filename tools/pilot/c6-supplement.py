"""Issue operating PFD for the installed C6 constructor, preserving the startup design."""

import json
from pathlib import Path

import ezdxf
import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle

root = Path(__file__).resolve().parents[1] / "planner/runs"
site = root / "c6-powder"
proof = json.loads((site / "commission/c6-supplement.json").read_text())
assert proof["pending"] == 1 and proof["fitted"] == "Recipe_CopperDust_C"
assert sum(c["count"] for c in proof["checks"]) == 707
out = site / "site-cad"
doc = ezdxf.new("R2010", setup=True)
doc.units = 0
ms = doc.modelspace()
palette = {
    "TITLE": ("#f0f6fc", 7),
    "BELT": ("#55e5c0", 3),
    "ORDER": ("#ffc66d", 30),
    "TEXT": ("#bdcfe0", 8),
    "POWDER": ("#60c9fc", 4),
}
for k, (_, c) in palette.items():
    doc.layers.add(k, color=c, linetype="DASHED" if k == "ORDER" else "CONTINUOUS")
fig = plt.figure(figsize=(16, 9), facecolor="#0c1a28")
ax = fig.add_axes((0, 0, 1, 1), xlim=(0, 160), ylim=(0, 90))
ax.axis("off")


def text(x, y, s, c="TEXT", size=1.55):
    ax.text(x, y, s, c=palette[c][0], weight="bold", size=size * 8)
    ms.add_text(
        s, height=0.8 * size, dxfattribs={"layer": c, "linetype": "CONTINUOUS"}
    ).set_placement((x, y))


def box(x, y, w, h, c, title, rows):
    ax.add_patch(
        Rectangle((x, y), w, h, edgecolor=palette[c][0], facecolor="#152e42", lw=1.5)
    )
    ms.add_lwpolyline(
        [(x, y), (x + w, y), (x + w, y + h), (x, y + h)],
        close=True,
        dxfattribs={"layer": c, "linetype": "CONTINUOUS"},
    )
    text(x + 1.6, y + h - 4.8, title, c, 1.63)
    for i, s in enumerate(rows):
        text(x + 1.6, y + h - 10 - 4.1 * i, s)


def link(pts, c):
    x, y = pts[-1]
    for line in (pts, [(x - 1.1, y + 0.8), (x, y), (x - 1.1, y - 0.8)]):
        ms.add_lwpolyline(line, dxfattribs={"layer": c})
        ax.plot(
            *zip(*line),
            lw=1.7,
            color=palette[c][0],
            ls="--" if c == "ORDER" and line == pts else "-",
        )


text(5, 82, "C6    /    Copper powder", "TITLE", 3.2)
text(110, 83, "PFD    03    /    OPERATION", "ORDER", 1.95)
text(
    5,
    75,
    "East works    •    Input rates at full production    •    Circuit 3    •    Phase 4",
    "TEXT",
    1.8,
)
box(
    5,
    46,
    30,
    22,
    "BELT",
    "514    /    Mine",
    ["240 ore/min", "Mk.2 miner", "Mk.3 belt to ST-101"],
)
box(
    42,
    46,
    31,
    22,
    "BELT",
    "C6    /    Smelting",
    ["8 × 30 ingots/min", "240 total per min", "Existing manifold"],
)
box(
    5,
    17,
    30,
    22,
    "ORDER",
    "W1    /    Surplus",
    ["4 smelters", "60 ingots/min target", "Keep 2,400 ore"],
)
box(
    42,
    17,
    31,
    22,
    "ORDER",
    "HM-1    /    Copper",
    ["100 per pickup", "Keep 182 ingots", "Up to 60 per issue"],
)
box(
    86,
    32,
    32,
    26,
    "POWDER",
    "C6    /    CN-101",
    ["100% constructor", "300 ingots/min", "50 powder/min", "ST-102 dispatch"],
)
box(
    125,
    32,
    30,
    26,
    "POWDER",
    "C8    /    Pasta",
    ["115.3 m feed", "200 powder", "1 cube per cycle", "C7 supplies cubes"],
)
link([(35, 56), (42, 56)], "BELT")
link([(73, 56), (79, 56), (79, 51), (86, 51)], "BELT")
link([(35, 28), (42, 28)], "ORDER")
link([(73, 28), (79, 28), (79, 38), (86, 38)], "ORDER")
link([(118, 45), (125, 45)], "POWDER")
text(87, 24, "If the supplemental order stops", "ORDER", 1.8)
text(87, 19, "Return C8 to 40% and CN-101 to 80%.")
text(87, 14.5, "The dedicated mine supports 40 powder/min.")
text(5, 7, "Solid lines    /    Installed belts", "BELT", 1.62)
text(51, 7, "Dashed lines    /    Foreman inventory transfers", "ORDER", 1.62)
text(116, 7, "Schematic    /    No route scale", "TEXT", 1.55)
doc.saveas(out / "C6-supply.dxf")
assert not ezdxf.readfile(out / "C6-supply.dxf").audit().errors
fig.savefig(out / "C6-supply.png", dpi=120)
