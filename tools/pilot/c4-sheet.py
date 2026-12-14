"""Installed geometry, circuit 8 tap and commissioning traces in game time."""

import json
from pathlib import Path

import ezdxf
import matplotlib

matplotlib.use("Agg")
import itertools

import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.ticker import ScalarFormatter

root = Path(__file__).resolve().parents[1] / "planner/runs/c4"
field = root / "commission"
cad = root / "site-cad"
kit = json.loads((field / "works.json").read_text())
report = json.loads((field / "c4-asbuilt.json").read_text())
(wire,) = report["wires"]
points = [[p[k] / 100 for k in "xyz"] for p in wire["sockets"]]
assert report["checks"][0]["count"] == kit["entities"] and points[-1] == kit["service"]
navy, panel, white, teal, blue, gold, grid = (
    "#081827",
    "#10293c",
    "#edf7ff",
    "#52e4c1",
    "#72beff",
    "#ffbd6c",
    "#416079",
)
plt.rcParams.update(
    {
        "figure.facecolor": navy,
        "axes.facecolor": panel,
        "axes.edgecolor": grid,
        "xtick.color": white,
        "ytick.color": white,
        "text.color": white,
        "font.size": 12,
        "axes.labelcolor": white,
        "grid.color": grid,
        "grid.alpha": 0.42,
    }
)
doc = ezdxf.new("R2010")
doc.units = 6
ms = doc.modelspace()
for name, c in [("PIERS", 3), ("FRAME", 8), ("PLANT", 4), ("POWER", 2), ("TAGS", 7)]:
    doc.layers.add(name, color=c)


def line(a, b, layer):
    ms.add_line(a, b, dxfattribs={"layer": layer})


def tag(x, y, z, s):
    ms.add_text(s, height=0.63, dxfattribs={"layer": "TAGS"}).set_placement((x, y, z))


def box(x, y, z, w, h, layer):
    xy = [
        (x + sx * w / 2, y + sy * h / 2, z)
        for sx, sy in [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    ]
    for a, b in zip(xy, xy[1:] + xy[:1]):
        line(a, b, layer)


fig = plt.figure(figsize=(16, 9))
fig.text(0.047, 0.92, "C4   /   North steel pipe hall", fontsize=27, weight="bold")
fig.text(
    0.048,
    0.867,
    "AS BUILT    •    250 COMPONENTS    /    10 FOUNDATION BASES    /    1 FIELD SPAN",
    color=teal,
    weight="bold",
)
ax = fig.add_axes([0.052, 0.365, 0.602, 0.402])
inset = fig.add_axes([0.717, 0.19, 0.23, 0.58])
for a in (ax, inset):
    a.grid(True)
    a.set_aspect("equal")
    a.yaxis.set_major_formatter(ScalarFormatter(useOffset=False))
    a.set_xlabel("X    /    east  →")
ax.set(xlim=(574, 642), ylim=(-1098, -1126))
ax.set_title(
    "01    Equipment centres   /   floor +128 m", loc="left", color=blue, pad=12
)
inset.set_title("02    Circuit 8    /    metres", loc="left", color=gold, pad=12)
inset.set(xlim=(566, 644), ylim=(-1023, -1130))
for a in ax, inset:
    a.add_patch(Rectangle((576, -1124), 64, 24, edgecolor=teal, facecolor="none", lw=2))
    a.plot(*zip(*(p[:2] for p in points)), color=gold, lw=2, marker="o")
box(608, -1112, 128, 64, 24, "PLANT")
for p in kit["pads"]:
    x, y, z = p["center"]
    box(x, y, z, 2, 2, "PIERS")
    ax.scatter(x, y, marker="s", facecolors="none", edgecolors=white, s=80)
for b in kit["members"]:
    line(b["p"], b["q"], "FRAME")
line(*points, "POWER")
tag(*points[0], "Grid 8 / 2146222190")
tag(*points[1], "C4 / 2146579298")
roots = [
    o
    for o in kit["roots"]
    if o["kind"] in ("Build_ConstructorMk1_C", "Build_StorageContainerMk2_C")
]
assert len(roots) == 5
for r, name in zip(
    sorted(roots, key=lambda r: r["xyz"][0]),
    ("C-01", "C-02", "C-03", "ST-101", "ST-102"),
):
    x, y, z = r["xyz"]
    c = teal if name.startswith("C") else gold
    ax.scatter(x, y, color=c, s=60)
    ax.text(x, y + 2.8, name, ha="center", color=c, weight="bold")
    ax.text(
        x,
        y + 4.8,
        "20/min" if c == teal else ("IN" if name.endswith("1") else "OUT"),
        ha="center",
        fontsize=10,
    )
    box(x, y, z, 0.4, 0.4, "PLANT")
    tag(x + 0.4, y, z, name)
for r in kit["roots"]:
    if "Splitter" in r["kind"] or "Merger" in r["kind"]:
        x, y, z = r["xyz"]
        tag(x, y, z, "Split" if "Splitter" in r["kind"] else "Merge")
        ax.scatter(x, y, color=blue, marker="D", s=55)
inset.text(577, -1090, "C4   +135 m", color=gold)
inset.text(620, -1028, "Grid   +125 m", ha="right", color=gold)
inset.text(602, -1078, f"{wire['length']:.2f} m\n3 Cable", color=gold, weight="bold")
fig.text(
    0.05,
    0.275,
    "DESIGN     90 steel ingots/min   →   3 constructors   →   60 steel pipes/min",
    fontsize=15,
    weight="bold",
)
fig.text(
    0.05,
    0.21,
    "□   Pier centres below floor         ◆   Splitter or merger          ●   Machine centre",
    color=blue,
)
fig.text(
    0.05,
    0.148,
    "Interbuilding transfers use the inventory worker. Heavy frames take priority over HM-1.",
)
fig.text(
    0.05,
    0.08,
    "World metres    /    south ↓    /    DXF uses game XYZ    /    12 MW process + 2 MW lighting allowance",
    color=teal,
)
fig.savefig(cad / "C4.png", dpi=125)
plt.close(fig)
doc.saveas(cad / "C4.dxf")

data = [
    json.loads(l) for l in (field / "duty.jsonl").read_text().splitlines() if l.strip()
]
data = [d for d in data if d["epoch"] == data[-1]["epoch"]]
t = [(d["play"] - data[0]["play"]) / 60 for d in data]
changes = [
    next(i for i, d in enumerate(data) if d.get("worker") == worker)
    for worker in (12, 13)
    if any(d.get("worker") == worker for d in data)
]
# The dock receives every finished pipe. Add observed withdrawals back
# to its inventory change. No missed transfer is possible when both persistent
# receipt timestamps are unchanged. Split on an ambiguous interval instead.
window = data[changes[-1] :]
window = window[
    max(
        [0]
        + [
            j
            for j in range(1, len(window))
            if window[j]["play"] - window[j - 1]["play"] >= 15
            and any(
                window[j].get(k) != window[j - 1].get(k)
                for k in ("c4Storage", "c4Delivery")
            )
        ]
    ) :
]
produced = window[-1]["pipe"] - window[0]["pipe"]
for a, b in itertools.pairwise(window):
    for k in ("c4Delivery", "c4Storage"):
        if b.get(k) and b[k] != a.get(k):
            produced += b[k]["quantity"]
seconds = window[-1]["play"] - window[0]["play"]
caption = (
    f"Dispatch dock    /    {produced} pipes received over {seconds} game seconds    •    {60 * produced / seconds:.1f}/min, including batch timing"
    if seconds
    else "Waiting for another sample"
)
print(caption)
fig, axes = plt.subplots(3, 1, figsize=(14, 9), sharex=True)
fig.subplots_adjust(left=0.085, right=0.94, bottom=0.1, top=0.78, hspace=0.31)
fig.text(0.07, 0.917, "C4   /   Commissioning under load", fontsize=26, weight="bold")
fig.text(
    0.071,
    0.861,
    "Factory telemetry     /     Dotted lines mark individual foundry checks and backup supply. Gaps show missing samples.",
    color=gold,
)
fig.text(0.071, 0.82, caption, color=teal, weight="bold")
for a, y, title, limit, c in zip(
    axes,
    (
        [sum(d["rates"]) for d in data],
        [d["hmf"] for d in data],
        [d["legacy"] for d in data],
    ),
    (
        "C4   /   rolling machine rate, pipes per minute",
        "Heavy modular frames per minute   •   original manufacturer",
        "Steel pipes held at manufacturer inlet",
    ),
    (60, 2, 0),
    (teal, blue, gold),
):
    a.grid(True)
    a.set_xlim(0, t[-1])
    a.set_ylim(0, max(max(y), limit) * 1.2)
    for v in changes:
        a.axvline(t[v], color=gold, ls=":")
    if limit:
        a.axhline(limit, ls="--", lw=1, color=white, alpha=0.6)
    a.set_title(title, loc="left", color=c, fontsize=13)
    a.set_title(f"Latest   {y[-1]:.2f}", loc="right", color=white, fontsize=13)
    start = 0
    for i in range(1, len(t) + 1):
        if i == len(t) or t[i] - t[i - 1] > 0.24:
            a.plot(t[start:i], y[start:i], lw=2.2, color=c, marker=".", ms=4)
            start = i
axes[-1].set_xlabel("Elapsed factory minutes")
fig.savefig(field / "c4-results.png", dpi=130)
print(
    "Elapsed",
    t[-1],
    "after change",
    t[-1] - t[changes[-1]],
    "minimum circuit 8 reserve",
    min(r["grid"] for r in data),
    "MW",
)
for k in ("c4Intake", "c4Delivery", "c4Storage"):
    x = {r[k]["time"]: r[k]["quantity"] for r in data if r.get(k)}
    print(k, len(x), sum(x.values()))
