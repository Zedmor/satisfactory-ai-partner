"""East basin as-built plan, 3D cable chords and measured grid response."""

import itertools
import json
from pathlib import Path

import ezdxf
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[1] / "planner/runs/g6"
src = root / "commission"
out = root / "site-cad"
out.mkdir(exist_ok=True)
a = json.loads((src / "as-built.json").read_text())
rows = list(map(json.loads, (src / "duty.jsonl").read_text().splitlines()))
pre = [r for r in rows if not r["connected"]]
post = rows[len(pre) :]
assert len(pre) >= 8 and all(r["connected"] and r["circuits"] == [3] for r in post)
assert post[-1]["play"] - post[0]["play"] >= 65
assert all(0 < b["time"] - r["time"] < 12 for r, b in itertools.pairwise(rows))
assert len(a["placements"]) == len(a["wires"]) == 6
result = {
    "samples": len(post),
    "seconds": post[-1]["play"] - post[0]["play"],
    "minMW": min(sum(r["gen"]) for r in post),
    "maxMW": max(sum(r["gen"]) for r in post),
    "minSpare": min(r["capacity"] - r["load"] for r in post),
    "battery": min(r["battery"] for r in post),
    "discharge": max(r["discharge"] for r in post),
}
print(result)
assert (
    result["minSpare"] >= 120 and result["battery"] >= 99.9 and result["discharge"] == 0
)
(src / "result.json").write_text(json.dumps(result, indent=2) + "\n")
doc = ezdxf.new("R2010", units=ezdxf.units.M)
m = doc.modelspace()
for name, color in [("CABLE", 3), ("GENERATOR", 30), ("MASTS", 4), ("NOTES", 7)]:
    doc.layers.add(name, color=color)
bg, ink, teal, orange, soft = "#091723", "#f3f7ff", "#59e6c0", "#ffbd60", "#abc6d6"
fig = plt.figure(figsize=(16, 10), facecolor=bg)


def panel(rect):
    ax = fig.add_axes(rect, facecolor="#112838")
    ax.tick_params(colors=soft, labelsize=10)
    ax.grid(color="#8eb5c2", alpha=0.18)
    for edge in ax.spines.values():
        edge.set_visible(False)
    return ax


def title(x, y, t, size=12, c=ink):
    fig.text(x, y, t, fontsize=size, color=c, weight="bold")


plan = panel([0.053, 0.19, 0.46, 0.62])
plan.set(aspect="equal", xlim=(1756, 2118), ylim=(504, 210))
detail = panel([0.56, 0.535, 0.395, 0.275])
load = panel([0.56, 0.155, 0.395, 0.27])


def cad(p):
    return p[0], -p[1], p[2]


feed = a["wires"][0]["xyz"][0]
names = {"Feed": feed} | {p["name"]: p["xyz"] for p in a["placements"]}
for name, p in names.items():
    x, y, z = p
    geo = name.startswith("G")
    col = orange if geo else ink
    radius = 8 if geo else 4 if name.startswith("T") else 1
    att = {"layer": "GENERATOR" if geo else "MASTS"}
    m.add_circle(cad(p), radius, dxfattribs=att)
    if name.startswith("T"):
        m.add_line(cad(p), cad((x, y, z + 27.7)), dxfattribs=att)
    m.add_text(
        f"{name}   EL {z:.2f}", height=2.5, dxfattribs={"layer": "NOTES"}
    ).set_placement((x + 3, -y + 5, z))
    plan.scatter(
        [x], [y], s=175 if geo else 58, color=col, marker="o" if geo else "s", zorder=5
    )
    dx, dy = {
        "Feed": (-10, 16),
        "T1": (7, 11),
        "T2": (6, 8),
        "P1": (8, 7),
        "P2": (-34, -16),
        "G61": (-58, -4),
        "G62": (8, -2),
    }[name]
    plan.annotate(
        name,
        (x, y),
        xytext=(dx, dy),
        textcoords="offset points",
        color=col,
        weight="bold",
        fontsize=12,
    )
for i, w in enumerate(a["wires"]):
    u, v = w["xyz"]
    m.add_line(cad(u), cad(v), dxfattribs={"layer": "CABLE"})
    plan.plot([u[0], v[0]], [u[1], v[1]], color=teal, lw=2)
    if i < 4:
        plan.annotate(
            f"{w['length']:.1f} m",
            ((u[0] + v[0]) / 2, (u[1] + v[1]) / 2),
            xytext=(12, -2) if i == 3 else (-63, -9) if i == 2 else (1, 13),
            textcoords="offset points",
            color=teal,
            fontsize=11,
        )
    if i < 4:
        detail.plot([u[0], v[0]], [u[2], v[2]], color=teal, lw=2.6)
        detail.scatter([u[0], v[0]], [u[2], v[2]], s=22, color=ink, zorder=4)
for name in ["T1", "T2"]:
    x, _, z = names[name]
    detail.plot([x, x], [z, z + 27.7], color=orange, lw=3)
    detail.annotate(
        name, (x, z + 27.7), xytext=(4, 8), textcoords="offset points", color=orange
    )
detail.set_ylim(-34, 183)
detail.set_ylabel("Z  /  m", color=soft)
times = [r["time"] - post[0]["time"] for r in rows]
load.plot(
    times,
    [r["capacity"] - r["load"] for r in rows],
    color=teal,
    lw=2,
    label="Grid spare",
)
load.plot(times, [sum(r["gen"]) for r in rows], color=orange, lw=2, label="G6 output")
load.set_ylim(0, 1.24 * load.get_ylim()[1])
load.axvline(0, color=ink, lw=1, ls="--")
load.set_ylabel("MW", color=soft)
load.legend(frameon=False, ncol=2, labelcolor=ink, loc="upper right")
load.set_xlabel("Seconds from first connected reading", color=soft)
title(
    0.055,
    0.938,
    "HAMBURG WORKS     /     POWER     /     G6                                          AS BUILT     •     01",
    12,
    orange,
)
title(0.054, 0.875, "East basin geothermal station", 27)
title(0.56, 0.9, "300–900 MW     /     Circuit 3", 19, teal)
title(
    0.56,
    0.865,
    "G61  Pure     •     G62  Normal     •     600 MW nominal mean",
    12,
    soft,
)
title(0.055, 0.83, "01    Plan     /     X east, Y south     /     metres", 13)
title(0.56, 0.83, "02    Feeder elevation     /     eastings in metres", 13)
title(0.56, 0.448, "03    Generation and grid reserve     /     measured", 13)
title(
    0.055,
    0.115,
    f"{sum(w['length'] for w in a['wires']):.1f} m of spans    /    {a['bill']['Cable']} Cable charged    /    2 towers + 2 poles",
    13,
    teal,
)
title(
    0.055,
    0.078,
    "P2 serves both south-facing sockets. Lines show terminal chords.",
    11,
    soft,
)
title(
    0.56,
    0.064,
    f"{result['seconds']:.0f} s connected    /    {result['minSpare']:.0f} MW minimum spare    /    {result['battery']:.0f}% battery",
    12,
    teal,
)
title(
    0.055,
    0.032,
    "Grid feed at (1780.9, 240.1, 156.0) m     •     CAD uses north-positive Y     •     Equipment symbols mark pivots",
    10,
    soft,
)
fig.savefig(out / "G6.png", dpi=130)
doc.saveas(out / "G6.dxf")
