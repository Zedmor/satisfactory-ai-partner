"""Generate a commissioning record from measured samples. No simulated points."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[1] / "planner/runs/n2/commission"


def rows(name):
    return [json.loads(s) for s in (root / name).read_text().splitlines()]


duty = rows("duty.jsonl")
assert len({r["epoch"] for r in duty}) == 1 and duty[-1]["dispatch"] > 0
proc = rows("process.jsonl")
t = proc[0]["t"]
points = [
    ((r["t"] - t) / 60, {q["Name"]: q["Amount"] for q in r["plant"]["InputInventory"]})
    for r in proc
    if r["t"] < duty[0]["time"]
]
points.extend(((r["time"] - t) / 60, r["inputs"]) for r in duty)
bg = "#091826"
ink = "#eaf3fb"
muted = "#aac3d6"
blue = "#62c9ff"
mint = "#54e2b5"
gold = "#ffc26b"
fig = plt.figure(figsize=(14, 8), facecolor=bg)


def label(x, y, text, size=13, c=ink):
    fig.text(x, y, text, fontsize=size, color=c, weight="bold")


label(0.06, 0.9, "N2    /    First fused frame dispatch", 24)
label(
    0.06,
    0.842,
    "HAMBURG     /     PHASE 4      •      COMMISSIONING SAMPLES",
    12,
    muted,
)
for x, title, val, color in [
    (0.06, "ST-105    /    DISPATCH", str(duty[-1]["dispatch"]) + " received", mint),
    (0.375, "BLENDER    /    RECENT RATE", f"{duty[-1]['rate']:.2f} / min", blue),
    (
        0.7,
        "CIRCUIT 3    /    MIN. BALANCE",
        f"{min(r['spare'] for r in duty):.0f} MW",
        gold,
    ),
]:
    label(x, 0.74, title, 11, muted)
    label(x, 0.66, val, 22, color)
label(
    0.06,
    0.55,
    "Material inside the blender    /    Complete recipe batches available per input",
    14,
)
ax = fig.add_axes((0.085, 0.16, 0.86, 0.31), facecolor=bg)
for item, qty, c in [
    ("Heavy Modular Frame", 1, mint),
    ("Aluminum Casing", 50, blue),
    ("Nitrogen Gas", 25, gold),
]:
    data = [(x, v[item] / qty) for x, v in points if item in v]
    ax.plot(*zip(*data), marker="o", ms=4, lw=2.5, c=c, label=item)
ax.set_yscale("symlog", linthresh=1)
ax.set_yticks([0, 1, 2, 4, 10, 20, 30], labels=["0", "1", "2", "4", "10", "20", "30"])
ax.axhline(1, c=muted, lw=1, ls="--")
ax.spines[:].set_visible(False)
ax.grid(alpha=0.15)
ax.tick_params(colors=muted, length=0, pad=7)
ax.legend(
    frameon=False, labelcolor=ink, ncol=3, loc="lower right", bbox_to_anchor=(1, 1)
)
label(
    0.085,
    0.063,
    "Minutes since first sample     •     Dashed line marks one batch. Duty samples cover "
    + str(duty[-1]["play"] - duty[0]["play"])
    + " s.",
    11,
    muted,
)
fig.savefig(root / "n2-results.png", dpi=140)
