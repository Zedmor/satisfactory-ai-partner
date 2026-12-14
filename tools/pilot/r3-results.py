"""Compare R3 production, R2 consumption and the next tier of electronics."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[1] / "planner/runs/r3/commission"
rows = [json.loads(t) for t in (root / "duty.jsonl").read_text().splitlines() if t]
rows = [v for v in rows if v["epoch"] == rows[-1]["epoch"]]
t = [(v["play"] - rows[0]["play"]) / 60 for v in rows]


def receipts(key):
    return {
        v["worker"][key]["time"]: v["worker"][key]["quantity"]
        for v in rows
        if v["worker"][key]
    }


def rate(k):
    return [sum(m["rate"] for m in v[k]) for v in rows]


boards = receipts("r3Boards")
assert t[-1] > 2 and boards
teal, blue, gold, white, navy, gray = (
    "#52e4c1",
    "#72beff",
    "#ffbd6c",
    "#edf7ff",
    "#081827",
    "#42617a",
)
plt.rcParams.update(
    {
        "figure.facecolor": navy,
        "axes.facecolor": "#10293c",
        "axes.edgecolor": gray,
        "xtick.color": white,
        "ytick.color": white,
        "text.color": white,
        "font.size": 12,
        "axes.labelcolor": white,
        "grid.color": gray,
        "grid.alpha": 0.42,
    }
)
fig, axes = plt.subplots(2, 2, figsize=(14, 8.6))
fig.subplots_adjust(
    left=0.071, right=0.956, bottom=0.19, top=0.815, hspace=0.38, wspace=0.16
)
fig.text(0.065, 0.921, "R3    /    Electronics production", weight="bold", fontsize=24)
fig.text(
    0.066,
    0.867,
    "Rolling output per factory minute    •    Dotted lines show design capacity    •    Time in factory minutes",
    color=gold,
)
for ax, (title, values, limit, c) in zip(
    axes.flat,
    [
        ("R3   /   Circuit boards", rate("assemblers"), 20, teal),
        ("R2   /   Computers", rate("computers"), 3.5, blue),
        ("Supercomputers", [v["sc"] for v in rows], 1.875, gold),
        ("Adaptive Control Units", [v["acu"] for v in rows], 1, teal),
    ],
):
    ax.grid(True)
    ax.set_xlim(0, t[-1])
    ax.set_ylim(0, limit * 1.12)
    ax.axhline(limit, ls=":", color=white, alpha=0.6)
    ax.set_title(title, loc="left", color=c, weight="bold", fontsize=13)
    ax.set_title(f"{values[-1]:.2f} / {limit:g}", loc="right", color=white, fontsize=13)
    for i in range(1, len(t)):
        if t[i] - t[i - 1] < 0.36:
            ax.plot(t[i - 1 : i + 1], values[i - 1 : i + 1], c=c, lw=2.2)
    ax.scatter(t, values, c=c, s=11)
fig.text(
    0.068,
    0.092,
    f"{sum(boards.values())} boards   /   {len(boards)} observed loads from R3 to R2",
    weight="bold",
    color=teal,
    fontsize=16,
)
fig.text(
    0.068,
    0.046,
    f"O2 plastic buffer   {rows[-1]['o2']:,}     •     R3 stops drawing at 1,400     •     Lowest circuit 3 reserve sampled   {min(r['reserve'] for r in rows):,.0f} MW",
    fontsize=13,
)
fig.savefig(root / "r3-results.png", dpi=140)
print(
    len(rows),
    t[-1],
    boards,
    rate("assemblers")[-1],
    rate("computers")[-1],
    rows[-1]["sc"],
    rows[-1]["acu"],
    min(v["reserve"] for v in rows),
)
