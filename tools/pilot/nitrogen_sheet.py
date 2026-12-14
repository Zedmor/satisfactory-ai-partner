"""Issue a supplemental process diagram and freight study for the cooling shift."""

import argparse
import json
from itertools import pairwise
from pathlib import Path

import ezdxf
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

from cooling_schedule import run

folder = Path(__file__).resolve().parents[1] / "planner/runs/n3"
cad = folder / "site-cad"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("trace", type=Path)
rows = [json.loads(line) for line in parser.parse_args().trace.read_text().splitlines()]
start = rows[0]
times = [r["play"] - start["play"] for r in rows]
loads = [r["dock"] + r["issued"] - start["issued"] - start["dock"] for r in rows]
assert times[-1] >= 350 and all(0 < b - a <= 14 for a, b in pairwise(times))
assert all(a <= b for a, b in pairwise(loads))
assert all(
    r["frames"] == 10
    and r["cooling"] == 55
    and abs(r["rate"] - 3.3) < 0.005
    and all(r["online"])
    and not r["discharge"]
    and not r["trip"]
    and r["battery"] == 100
    for r in rows
)
assert min(r["spare"] for r in rows) >= 150
assert abs(loads[-1] - times[-1] * 0.055) <= 2
assert min(r["gas"] for r in rows) > 900 and min(r["sinks"] for r in rows) >= 36
power = round(max(r["mw"] for r in rows), 1)
assert power < 39
dark = "#0c1b29"
blue = "#70caff"
white = "#edf5fa"
green = "#61e3bd"
amber = "#ffc068"
muted = "#aec4d6"
doc = ezdxf.new("R2010", setup=True)
doc.units = 0
space = doc.modelspace()
for k, color in [("FLOW", 3), ("NOTES", 7), ("RESERVE", 30), ("GAS", 4)]:
    doc.layers.add(k, color=color)


def layer(c):
    return {blue: "GAS", amber: "RESERVE", green: "FLOW"}.get(c, "NOTES")


fig = plt.figure(figsize=(16, 9), facecolor=dark)
ax = fig.add_axes([0, 0, 1, 1], xlim=(0, 160), ylim=(0, 90))
ax.axis("off")


def label(x, y, text, size=15, c=white):
    ax.text(x, y, text, fontsize=size, color=c, weight="bold")
    space.add_text(
        text, height=0.092 * size, dxfattribs={"layer": layer(c)}
    ).set_placement((x, y))


def box(x, y, w, h, c, lines):
    ax.add_patch(Rectangle((x, y), w, h, ec=c, fc="#14293c", lw=1.4))
    space.add_lwpolyline(
        [(x, y), (x + w, y), (x + w, y + h), (x, y + h)],
        close=True,
        dxfattribs={"layer": layer(c)},
    )
    for i, line in enumerate(lines):
        label(
            x + 2, y + h - 5 - 4 * i, line, 15 if i == 0 else 13, c if i == 0 else white
        )


def flow(pts, color):
    x, y = pts[-1]
    for seg in [pts, [(x - 1, y + 0.6), (x, y), (x - 1, y - 0.6)]]:
        ax.plot(*zip(*seg), lw=2, c=color)
        space.add_lwpolyline(seg, dxfattribs={"layer": layer(color)})


label(5, 83, "N3    /    Cooling for the rocket order", 26)
label(124, 83, "PFD   03   /   SHIFT", 17, amber)
label(
    5,
    77,
    "Temporary operating point    •    Rates per minute    •    Gas and water in m³    •    Shipments use actual inventory",
    15,
    muted,
)
box(
    5,
    52,
    38,
    20,
    blue,
    [
        "N1    /    Outlet 42",
        "Nitrogen supply   75",
        "Stored gas   7.5 draw",
        "N2 stays on outlet 40",
    ],
)
box(
    5,
    28,
    38,
    19,
    green,
    [
        "N3    /    Heat Sinks",
        "6 made  +  0.6 from stock",
        "30 Alclad Sheets",
        "18 Copper Sheets",
    ],
)
box(
    55,
    38,
    40,
    30,
    green,
    [
        "N3    /    Blender 55%",
        "Nitrogen   82.5",
        "Water   16.5",
        "Heat Sinks   6.6",
        "Rubber   6.6",
        "Cooling Systems   3.3",
    ],
)
flow([(43, 61), (55, 61)], blue)
flow([(43, 36), (49, 36), (49, 44), (55, 44)], green)
box(
    109,
    52,
    46,
    20,
    amber,
    [
        "T2    /    Rocket production",
        "Next issue   50, then 30",
        "Keep   160 at N3",
        "30 supports 10 rockets",
    ],
)
box(
    109,
    28,
    46,
    19,
    amber,
    [
        "T1    /    Turbo Motors",
        "Issue   40 at a time",
        "Keep   100 at N3",
        "40 supports 10 motors",
    ],
)
flow([(95, 54), (102, 54), (102, 62), (109, 62)], amber)
flow([(102, 54), (102, 37), (109, 37)], amber)
label(55, 31, "ST-106    /    Dispatch", 15, green)
label(55, 27, "70 units per 10 rockets", 13)
label(5, 19, "Return to 50%    /    3 per minute", 18, green)
label(
    5,
    13,
    "Stop the extra draw after 220 game minutes or when the order is issued. Return early below 900 m³ in the hall tank,",
    14,
)
label(
    5,
    8,
    "36 Heat Sinks in the blender or 150 MW spare. Keep the Foreman running. Check reserves after a save reload.",
    14,
)
fig.savefig(cad / "N3-shift.png", dpi=125)
doc.saveas(cad / "N3-shift.dxf")
assert not ezdxf.readfile(cad / "N3-shift.dxf").audit().errors
plt.close(fig)
fig = plt.figure(figsize=(16, 9), facecolor=dark)


def line(x, y, t, c=white, size=16):
    fig.text(x, y, t, color=c, weight="bold", fontsize=size)


line(0.06, 0.91, "Rocket supply    /    Cooling dispatch", size=27)
line(
    0.06,
    0.85,
    f"{len(rows)} readings over {times[-1]} game seconds    •    N2 and N3 blenders together drew {power} MW    •    Battery stayed full",
    muted,
)
line(0.06, 0.75, "N3 dock    /    Measured arrivals", green, 19)
line(0.55, 0.75, "Time to rocket dispatch    /    Model", amber, 19)
left = fig.add_axes([0.084, 0.34, 0.373, 0.34], facecolor=dark)
left.plot(
    times, [v * 0.055 for v in times], color=muted, ls="--", label="3.3/min target"
)
arrival = next(i for i, t in enumerate(times) if t >= 150)
observed = (loads[-1] - loads[arrival]) * 60 / (times[-1] - times[arrival])
left.axvspan(0, 150, alpha=0.08, color=blue)
left.step(times, loads, where="post", lw=3, color=green, label="Received")
left.tick_params(colors=muted, labelsize=12)
left.grid(axis="y", alpha=0.2)
left.spines[:].set_visible(False)
left.legend(frameon=False, loc="upper left", labelcolor=white, fontsize=14)
left.set_xlabel("Game seconds   /   First 150 s shaded", color=muted, fontsize=13)
left.set_ylim(bottom=0)
for j, (name, policy, boosted, c) in enumerate(
    [
        ("Original dispatch", False, False, muted),
        ("Paired lots", True, False, blue),
        ("Paired lots + stored gas", True, True, green),
    ]
):
    t, _ = run(policy, boost=boosted)
    y = 0.61 - 0.132 * j
    line(0.55, y + 0.035, name, white, 14)
    fig.add_artist(
        Rectangle(
            (0.55, y), 0.32 * t / 330, 0.019, facecolor=c, transform=fig.transFigure
        )
    )
    line(0.88, y, f"{t:.0f} min", c, 15)
line(
    0.06,
    0.20,
    f"{loads[-1]} received   •   {observed:.2f}/min after belt travel",
    green,
    16,
)
line(0.55, 0.20, "From the 15:54 Pacific save on Dec 13", amber, 16)
line(
    0.06,
    0.11,
    "Estimates end at the rocket dock. They assume other materials arrive on time and a 30-second worker interval.",
    muted,
    14,
)
line(
    0.06,
    0.06,
    "The elevator counts deliveries separately. Watch the gas reserve and Nuclear Pasta before launch.",
    muted,
    14,
)
fig.savefig(cad / "N3-dispatch.png", dpi=125)
(folder / "commission/n3-shift.json").write_text(
    json.dumps(
        {
            "seconds": times[-1],
            "received": loads[-1],
            "power": power,
            "rate": 3.3,
            "minutes": 220,
        },
        indent=2,
    )
    + "\n"
)
