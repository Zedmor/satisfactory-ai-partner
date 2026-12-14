"""C8 switched feeder scope. Saved wiring and proposed work use separate CAD layers."""

import json
import sys
from pathlib import Path

import ezdxf
import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle

data = json.loads(Path(sys.argv[1]).read_text())
out = Path(__file__).resolve().parents[1] / "planner/runs/g5/site-cad"
out.mkdir(exist_ok=True, parents=True)
doc = ezdxf.new("R2010", setup=True)
doc.units = 6
ms = doc.modelspace()
for layer, c in [
    ("DECK", 8),
    ("IN_SERVICE", 5),
    ("RETIRE", 30),
    ("SCOPE", 3),
    ("LABEL", 7),
]:
    doc.layers.add(layer, color=c)
ink = "#143044"
blue = "#216596"
green = "#047465"
rust = "#b34914"
fig = plt.figure(figsize=(14, 8), facecolor="#f7fafc")
plan = fig.add_axes([0.07, 0.12, 0.36, 0.74])
plan.set(
    xlim=(1427, 1456),
    ylim=(156, 96),
    aspect="equal",
    xlabel="East · m",
    ylabel="South · m",
)
plan.grid(color="#dae3e9", lw=0.65)
plan.set_axisbelow(True)
plan.tick_params(labelsize=9)
for x, y, z in data["tiles"]:
    plan.add_patch(Rectangle((x - 4, y - 4), 8, 8, ec="#bccfd8", fc="#eff5f7"))
    ms.add_lwpolyline(
        [(x + a, -y + b) for a, b in [(-4, -4), (4, -4), (4, 4), (-4, 4)]],
        close=True,
        dxfattribs={"layer": "DECK", "elevation": z + 0.5},
    )


def cable(points, layer, color, style="-"):
    plan.plot(*zip(*(p[:2] for p in points)), color=color, lw=2, ls=style)
    ms.add_polyline3d([(x, -y, z) for x, y, z in points], dxfattribs={"layer": layer})


def label(point, name, dx, dy, color):
    x, y, z = point
    plan.scatter([x], [y], s=40, color=color, zorder=5)
    plan.text(x + dx, y + dy, name, size=9, weight="bold", color=color, va="center")
    ms.add_text(name, height=0.55, dxfattribs={"layer": "LABEL"}).set_placement(
        (x + dx, -y - dy, z)
    )


a, b = data["conductors"]
c7, c8 = a["ends"]
_, pa = b["ends"]
switch = [1448, 132, 176]
storage = [1448, 148, 176]
cable(a["ends"], "RETIRE", rust)
cable(b["ends"], "IN_SERVICE", blue)
# The concept lines join plan centres only. They are not field wire elevations.
for p, q in [(c7, switch), (switch, c8), (c8, storage)]:
    cable([[*p[:2], 176], [*q[:2], 176]], "SCOPE", green, "--")
label(c7, "C7   4/4", -12, 0, blue)
label(c8, "C8   2/4", -12, -0.3, blue)
label(pa, "PA-101", -6, 2, blue)
label(switch, "S1", 1.5, 0.2, green)
label(storage, "B1", 1.5, 0, green)
plan.text(1430, 116, "Existing span", color=rust, fontsize=10)
plan.text(1430, 151, "Deck +176 m", color=ink, fontsize=10)


def note(x, y, text, size=12, color=ink, bold=False):
    fig.text(
        x,
        y,
        text,
        color=color,
        fontsize=size,
        va="top",
        weight="bold" if bold else "normal",
        linespacing=1.45,
    )


note(0.065, 0.965, "C8    /    Accelerator power", 24, ink, True)
note(0.067, 0.905, "01    SAVED FEEDER    ·    PLAN", 13, blue, True)
note(0.44, 0.94, "02    PROPOSED ISOLATION    /    AFTER THE ORDER", 14, green, True)
note(
    0.44,
    0.875,
    "Replace the orange span with C7 → S1 → C8. Keep the blue\naccelerator lead. Add B1 at C8, taking the pole to 3 of 4 links.\nGreen dashes show routes in plan. Survey sockets before wiring.",
)
note(
    0.44,
    0.72,
    "S1    Manual switch       1448, 132, +176 m\nB1    Power Storage       1448, 148, +176 m",
    13,
    green,
    True,
)
note(0.44, 0.603, "03    POWER AND STOCK", 14, blue, True)
note(
    0.44,
    0.545,
    "Circuit 3 already has one shared 100 MWh unit. A second unit\nadds at most 10 minutes at a 600 MW deficit when full. Allow\nup to 100 MW of charging load. A closed switch shares storage.",
)
bill = data["estimate"]
note(
    0.44,
    0.392,
    "   ·   ".join(f"{v} {k}" for k, v in list(bill.items())[:3])
    + "\n"
    + "   ·   ".join(f"{v} {k}" for k, v in list(bill.items())[3:])
    + "\nAllow three cable runs. Measure the final spans on site.",
    12,
    rust,
)
note(0.44, 0.24, "04    FIELD HOLD", 14, blue, True)
note(
    0.44,
    0.183,
    "Confirm clearances and a maintenance aisle. Stop PA-101 before\ncutover. Test isolation with B1 charged, check branch power and\nrestore the original span if the branch fails.",
)
note(
    0.067,
    0.049,
    "C8-E01   /   Design only    •    Existing cable ends from save "
    + data["sha"][:12]
    + "    •    DXF Y north    •    SCOPE layer at deck level",
    10,
)
dest = out / "C8-feeder.dxf"
doc.saveas(dest)
check = ezdxf.readfile(dest)
assert not check.audit().has_errors
assert len(check.modelspace().query('POLYLINE[layer=="SCOPE"]')) == 3
fig.savefig(out / "C8-feeder.png", dpi=145)
plt.close(fig)
