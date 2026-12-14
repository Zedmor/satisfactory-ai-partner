"""Generate a field record from timed O2 samples and the corresponding game save."""

import itertools
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

root = Path(__file__).resolve().parents[1] / "planner/runs/o2"
folder = root / "commission/design"


def load(name):
    return json.loads((folder / (name + ".json")).read_text())


proof = load("as-built")
assert proof["ramp"]["shards"] == [0, 1]
full = load("full")
rows = [
    r
    for r in map(json.loads, (folder / "ramp.jsonl").read_text().splitlines())
    if r["epoch"] == full["epoch"]
]
assert rows[0]["shards"] == [1, 0]
for a, b in itertools.pairwise(rows):
    assert 0 < b["play"] - a["play"] < 25 and 0 < b["time"] - a["time"] < 27
active = [r for r in rows if r["time"] > full["time"]]
elapsed = active[-1]["play"] - active[0]["play"]
assert elapsed >= 180
assert all(
    r["shards"] == [0, 1]
    and r["mw"] > 333
    and r["battery"] > 99
    and r["discharge"] == 0
    and r["inlet"] > 1
    and r["plastic"] >= 79.9
    and r["oil"] > 119.9
    and r["c1"] >= 800
    for r in active
)
last = rows[-1]


def stamp(t):
    return datetime.fromtimestamp(t, ZoneInfo("America/Los_Angeles")).strftime(
        "%H:%M:%S"
    )


time = [(r["play"] - rows[0]["play"]) / 60 for r in rows]
mark = (active[0]["play"] - rows[0]["play"]) / 60
bg, card, line, gray, white, green, gold, blue = (
    "#0b1721",
    "#142433",
    "#344659",
    "#acbed2",
    "#f2f6fa",
    "#64edc0",
    "#ffbe61",
    "#85bcff",
)
fig = plt.figure(figsize=(16, 9), facecolor=bg)


def text(x, y, s, size, c=white, bold=False):
    fig.text(x, y, s, fontsize=size, color=c, weight="bold" if bold else "normal")


text(
    0.052,
    0.936,
    "HAMBURG    /    NORTH POLYMER WORKS      •      O2-A    +    G4",
    13,
    green,
    True,
)
text(0.728, 0.936, f"{stamp(rows[0]['time'])} – {stamp(last['time'])}   PST", 12, gray)
text(
    0.052,
    0.862,
    "One Power Shard moves from limestone to fuel generation",
    24,
    white,
    True,
)
text(
    0.052,
    0.808,
    f"{elapsed} game seconds at 80 plastic/min and 333 MW across {len(active)} samples.    B1 stayed full.    C1 supplied the northern beam assembler.",
    13,
    gray,
)
for i, (name, unit, key, color) in enumerate(
    [
        ("Plastic", "/min", "plastic", green),
        ("Generator output", "MW", "mw", blue),
        ("Generator inlet", "m³", "inlet", gold),
        ("Encased beams", "/min", "beams", green),
        ("C1 concrete", "items", "c1", blue),
        ("O2 plastic stock", "items", "stock", gold),
    ]
):
    x = 0.064 + 0.307 * (i % 3)
    y = 0.493 - 0.31 * (i // 3)
    vals = [r[key] for r in rows]
    text(x, y + 0.211, name, 14, white, True)
    text(x, y + 0.177, f"{vals[0]:,.1f}  →  {vals[-1]:,.1f} {unit}", 12, color)
    ax = fig.add_axes([x, y, 0.259, 0.151], facecolor=card)
    ax.plot(
        time,
        vals,
        lw=2.4,
        color=color,
        drawstyle="steps-post" if i in [0, 1] else "default",
    )
    ax.axvline(mark, ls=":", lw=1.5, color=gray)
    ax.set_xlim(0, time[-1])
    gap = max(1, (max(vals) - min(vals)) * 0.25)
    ax.set_ylim(max(0, min(vals) - gap), max(vals) + gap)
    ax.yaxis.set_major_locator(MaxNLocator(4))
    ax.xaxis.set_major_locator(MaxNLocator(6, integer=True))
    for spine in ax.spines.values():
        spine.set_color(line)
    ax.tick_params(colors=gray, labelsize=9)
    ax.grid(alpha=0.5, color=line)
text(
    0.052,
    0.106,
    "R2 and R3 together need 136 plastic/min. Line A leaves a 56/min gap before any deliveries to the original board line.",
    14,
    gold,
    True,
)
text(
    0.052,
    0.057,
    "Game minutes since test start    /    Dotted line marks first 333 MW reading    /    FRM output estimates    /    "
    + proof["save"]
    + "    ·    "
    + proof["hash"][:12],
    11,
    gray,
)
fig.savefig(root / "site-cad/O2-ramp.png", dpi=120)
print(
    "full window",
    elapsed,
    "inlet min",
    min(r["inlet"] for r in active),
    "fuel rate",
    last["fuel"],
    "C1",
    last["c1"],
    "beams",
    last["beams"],
)
