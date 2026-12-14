"""Show the measured main circuit before and after the G5 tie-in."""

import json
import statistics
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import itertools

import matplotlib.pyplot as plt
from matplotlib.ticker import StrMethodFormatter

folder = Path(__file__).resolve().parents[1] / "planner/runs/g5/commission"
rows = [json.loads(s) for s in (folder / "duty.jsonl").read_text().splitlines()]
assert all(
    0 < b["play"] - a["play"] < 16 and 0 < b["time"] - a["time"] < 16
    for a, b in itertools.pairwise(rows)
)
a = [r for r in rows if not r["connected"]]
b = rows[len(a) :]
assert a and b and rows == a + b and all(r["connected"] for r in b)
assert b[-1]["play"] - b[0]["play"] >= 60


def metrics(s):
    margins = [r["base"] - r["load"] for r in s]
    geo = [sum(r["gen"]) for r in s]
    return {
        "samples": len(s),
        "seconds": s[-1]["play"] - s[0]["play"],
        "lowest": min(margins),
        "mean": statistics.mean(margins),
        "geoMean": statistics.mean(geo),
        "geoRange": [min(geo), max(geo)],
        "batteryLow": min(r["battery"] for r in s),
        "lowestPctLoad": min(100 * v / r["load"] for r, v in zip(s, margins)),
    }


pre, post = metrics(a), metrics(b)
print(pre, post)
(folder / "result.json").write_text(
    json.dumps({"isolated": pre, "parallel": post}, indent=2) + "\n"
)
x = [r["play"] - b[0]["play"] for r in rows]
ink, teal, amber, bg, muted = "#f4f7fb", "#47e2c0", "#ffbc59", "#0b1926", "#bed3e3"
fig = plt.figure(figsize=(15, 9), facecolor=bg)


def text(x, y, label, c=ink, size=12):
    fig.text(x, y, label, fontsize=size, weight="bold", color=c)


text(0.055, 0.92, "G5    /    Plateau geothermal station", size=25)
text(
    0.055, 0.852, "MAIN GRID    /    MEASURED GENERATION AND DEMAND     •     MW", muted
)
for l, title, val in [
    (0.055, "Average G5 output", post["geoMean"]),
    (0.37, "Lowest spare before", pre["lowest"]),
    (0.68, "Lowest spare after", post["lowest"]),
]:
    text(l, 0.77, title, muted)
    text(l, 0.709, f"{val:,.0f} MW", teal if val > 0 else amber, 21)
ax = fig.add_axes([0.083, 0.22, 0.845, 0.4], facecolor="#12293b")
for s, k, c in [("Generation", "base", teal), ("Consumption", "load", amber)]:
    ax.plot(x, [r[k] for r in rows], label=s, lw=2.2, c=c)
ax.axvline(0, c=ink, ls="--", lw=1)
ax.tick_params(colors=muted)
ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
ax.set_xlim(x[0], x[-1])
ax.grid(alpha=0.17)
ax.spines[:].set_visible(False)
ax.legend(ncol=2, loc="upper left", frameon=False, labelcolor=ink)
text(0.08, 0.146, "Game seconds relative to the first connected sample", muted, 11)
text(
    0.08,
    0.084,
    f"Three pure geysers   /   {post['seconds']} s connected   /   lowest charge {post['batteryLow']:.1f}%   /   600 MW combined rated minimum",
    ink,
    12,
)
fig.savefig(folder / "g5-results.png", dpi=135)
