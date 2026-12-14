"""Generate the field layout and line profile from the G5 survey or save."""

import json
import math
from pathlib import Path

import ezdxf
import matplotlib

matplotlib.use("Agg")
import itertools

import matplotlib.pyplot as plt
import numpy as np

root = Path(__file__).resolve().parents[1] / "planner/runs/g5"
src = root / "commission"


def read(name):
    return json.loads((src / (name + ".json")).read_text())


design = read("design")
a = read("as-built") if (src / "as-built.json").exists() else None
out = root / "site-cad"
out.mkdir(exist_ok=True)
doc = ezdxf.new("R2010", units=ezdxf.units.M)
model = doc.modelspace()
for label, n in [("TRUNK", 3), ("GEO", 30), ("FOUNDATIONS", 4), ("NAMES", 7)]:
    doc.layers.add(label, color=n)
ink, teal, amber, bg, muted = "#f4f7fb", "#47e2c0", "#ffbc59", "#0b1926", "#bed3e3"
fig = plt.figure(figsize=(16, 10), facecolor=bg)


def panel(box):
    ax = fig.add_axes(box, facecolor="#11293b")
    ax.tick_params(colors=muted, labelsize=9)
    ax.grid(color="#48647a", alpha=0.4)
    for s in ax.spines.values():
        s.set_visible(False)
    return ax


route = panel([0.06, 0.16, 0.405, 0.65])
route.set(xlim=(340, 900), ylim=(1060, 392), aspect="equal")
detail = panel([0.484, 0.437, 0.231, 0.374])
detail.set(xlim=(410, 544), ylim=(555, 418), aspect="equal")
profile = panel([0.49, 0.141, 0.45, 0.201])


def text(x, y, t, col=ink, sz=12):
    fig.text(x, y, t, color=col, fontsize=sz, weight="bold")


def world(p):
    return (p[0], -p[1], p[2])


P = {"N1": design["endpoint"], **{k: v["xyz"] for k, v in design["units"].items()}}
if a:
    P.update({p["name"]: p["xyz"] for p in a["placements"]})
for k, (x, y, z) in P.items():
    geo = k.startswith("G")
    color = amber if geo else teal
    model.add_circle(
        (x, -y, z),
        8 if geo else 4,
        dxfattribs={"layer": "GEO" if geo else "FOUNDATIONS"},
    )
    model.add_text(
        k + f"   Z{z:.2f}", height=2, dxfattribs={"layer": "NAMES"}
    ).set_placement((x + 5, -y + 5, z))
    for ax in (route, detail):
        if ax == route and geo:
            continue
        if ax == detail and not geo and k != "T5":
            continue
        ax.scatter(x, y, c=color, s=62, zorder=3)
        ax.annotate(
            k if ax == route else k + f"   +{z:.1f}",
            (x, y),
            xytext=(7, 6) if k != "G51" else (-63, 9),
            textcoords="offset points",
            color=ink,
            fontsize=10,
            weight="bold",
        )


def rise(p, v):
    return [p[0], p[1], p[2] + v]


trunk = [P["N1"]] + [rise(P["T" + str(i)], 27.7) for i in range(1, 6)]
lines = list(itertools.pairwise(trunk)) + [
    (rise(P["T5"], 12.1), P["G5" + str(i)]) for i in range(1, 4)
]
if a:
    lines = [w["xyz"] for w in a["wires"]]
assert len(lines) == 8
d = 0
for i, (p, q) in enumerate(lines):
    assert math.dist(p, q) < (225 if i < 5 else 96)
    model.add_line(
        world(p), world(q), dxfattribs={"layer": "TRUNK" if i < 5 else "GEO"}
    )
    ax = route if i < 5 else detail
    ax.plot([p[0], q[0]], [p[1], q[1]], color=teal if i < 5 else amber, lw=2, zorder=2)
    if i >= 5:
        continue
    t = np.linspace(0, 1, 81)
    z = p[2] + (q[2] - p[2]) * t
    dd = math.dist(p, q)
    profile.plot(d + dd * t, z, color=teal, lw=2)
    profile.plot(d + dd * t, z - 24 * t * (1 - t), color=muted, ls="--", lw=1)
    if not i:
        profile.text(d, p[2] + 19, "N1", color=ink)
    d += dd
    profile.vlines(d, q[2] - 27.7, q[2], color=amber, lw=2)
    profile.text(d, q[2] + 19, "T" + str(i + 1), color=ink, ha="center")
profile.set(ylim=(70, 410))
text(0.052, 0.923, "G5    /    Plateau geothermal station", sz=26)
text(
    0.052,
    0.867,
    ("SAVE VERIFIED" if a else "SURVEY   /   BEFORE CONSTRUCTION")
    + "     •     NORTH UP     /     GAME METRES     /     CAD Y INVERTED",
    muted,
    11,
)
text(0.735, 0.782, "Three pure geysers", amber, 16)
for i, t in enumerate(
    [
        "600 MW minimum",
        "1,200 MW average",
        "1,800 MW maximum",
        "",
        "5 new towers",
        f"{d:.1f} m of trunk",
        "Circuit 3 via N1",
        "",
        "Ratings vary with time.",
        "Verify battery reserve.",
    ]
):
    text(0.735, 0.733 - i * 0.032, t, ink if i < 3 else muted, 11)
text(0.49, 0.374, "Line profile    /    socket elevations in metres", sz=13)
text(0.49, 0.08, "Dashed curve shows the 6 m survey allowance for sag.", muted, 10)
text(
    0.06,
    0.091,
    f"N1 to T5    /    5 spans    /    longest {max(math.dist(*w) for w in lines[:5]):.1f} m",
    teal,
    12,
)
text(
    0.06,
    0.048,
    "Existing N1 high terminal at +127.8 m. T5 distributes power locally.",
    muted,
    10,
)
doc.saveas(out / "G5.dxf")
assert not ezdxf.readfile(out / "G5.dxf").audit().errors
fig.savefig(out / "G5.png", dpi=140)
