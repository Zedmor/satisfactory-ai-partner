"""Field card for the P1 exposure incident. Quantities are commissioning stocks."""

from pathlib import Path

import json
import ezdxf
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

root = Path(__file__).resolve().parents[1] / "planner/runs/p1/commission"
navy, white, amber, sea, gray, red = (
    "#0b1926",
    "#f2f8ff",
    "#ffc16a",
    "#55e6ca",
    "#b4ccdf",
    "#ff887d",
)
fig = plt.figure(figsize=(16, 10), facecolor=navy)


def label(x, y, s, c=white, size=13, weight="normal"):
    fig.text(x, y, s, color=c, fontsize=size, weight=weight)


label(0.044, 0.937, "P1   /   Radiation protection", size=26, weight="bold")
label(0.753, 0.941, "FIELD NOTE     •     12 DEC 2026", amber, 12, "bold")
label(
    0.045,
    0.89,
    "ALUMINUM WORKS     /     HOLD EXPOSED WALKWAYS UNTIL EQUIPPED",
    red,
    13,
    "bold",
)
ax = fig.add_axes([0.045, 0.425, 0.423, 0.409], facecolor="#152d3d")
ax.set(xlim=(1340, 1482), ylim=(641, 551), aspect="equal")
ax.tick_params(colors=gray, labelsize=10)
ax.grid(color=gray, alpha=0.18)
ax.set_xlabel("World metres    /    east →     south ↓     /     deck Z 148", color=gray)
doc = ezdxf.new("R2010", units=ezdxf.units.M)
cad = doc.modelspace()
for layer, color in [("DECK", 8), ("WALK", 3), ("EXPOSED", 1), ("CLEAR", 4)]:
    doc.layers.add(layer, color=color)


def tile(x, y, w, h, layer="DECK"):
    ax.add_patch(Rectangle((x, y), w, h, facecolor="#21445a", edgecolor=gray, lw=0.7))
    corners = [(x + i, -y - j, 148) for i, j in [(0, 0), (w, 0), (w, h), (0, h), (0, 0)]]
    cad.add_polyline3d(corners, dxfattribs={"layer": layer})


tile(1368, 516, 40, 40)
tile(1368, 556, 8, 40)
check = json.loads((root / "walk-check.json").read_text())
counts = {p["part"]: p["count"] for p in check["checks"]}
for route in ["east", "sw"]:
    kit = json.loads((root / f"{route}-kit.json").read_text())
    assert counts[route] == len(kit["roots"])
    for part in kit["roots"]:
        if "Foundation_Concrete_8x1" in part["kind"]:
            x, y, z = part["xyz"]
            assert z == 147.5
            tile(x - 4, y - 4, 8, 8, "WALK")
    for row in (root / f"{route}-walk.jsonl").read_text().splitlines():
        _, state, _ = json.loads(row)
        if state["mode"] != "foot":
            continue
        loc = state["position_cm"]
        x, y, z = [loc[k] / 100 for k in "xyz"]
        danger = state["in_radiation_zone"]
        layer = "EXPOSED" if danger else "CLEAR"
        cad.add_circle((x, -y, z), .36, dxfattribs={"layer": layer})
        ax.scatter(x, y, s=13, color=red if danger else sea, zorder=5)
for x, y, tx, ty, title, color in [
    (1372, 567, 1385, 565, "Exposed roof access", red),
    (1372, 589, 1385, 579, "Parked tractor", amber),
    (1452.86, 592, 1424, 606, "East test aborted", red),
    (1356, 601.84, 1366, 610, "First clear reading", sea),
    (1356, 625, 1366, 627, "100 HP  /  (1356, 625)", sea),
]:
    ax.annotate(title, (x, y), (tx, ty), color=color, size=11, weight="bold",
                arrowprops={"arrowstyle": "-", "color": color, "lw": 1.4})
    cad.add_text(title, height=1.35).set_placement((tx, -ty, 148))
cad.add_text("P1 / Deck edges and sampled Pioneer positions / metres / north = -game Y",
             height=1.7).set_placement((1340, -642, 148))
doc.saveas(root / "P1-walks.dxf")
assert not ezdxf.readfile(root / "P1-walks.dxf").audit().errors
label(0.045, 0.334, "Dots show readings on one crossing. Exposure can return.", gray, 12)
label(0.045, 0.29, "STOCK CHECK    /    23:28 PST", sea, 12, "bold")
label(0.045, 0.245, "12 Mycelia and 4 Biomass at (761, −911, 101)")
label(0.045, 0.205, "52 Wood at the HUB   •   51 coupons at the Sink")
label(0.045, 0.165, "No suit or iodine filters. Keep the roof closed.", amber)
label(0.045, 0.133, "Other bulk supplies are in storage. Shop offers locked.", gray, 12)
label(0.51, 0.81, "FIRST KIT    /    SHOP ROUTE", sea, 13, "bold")
for i, (title, a, b) in enumerate(
    [
        (
            "01     Research Fabric in the MAM",
            "Gather 13 Mycelia for 25 total. Convert 20 Wood",
            "into 100 Biomass. Check the Fabric shop unlock.",
        ),
        (
            "02     Buy 200 Fabric for 6 coupons",
            "Use 50 for Gas Mask research with 10 Coal and",
            "50 Steel Pipe. Reserve 50 Fabric for the suit.",
        ),
        (
            "03     Complete the Tier 7 milestone",
            "Make 50 Gas Filters from the other 100 Fabric,",
            "200 Coal and 100 Iron Plates. Add 100 Aluminum",
        ),
        (
            "04     Craft the suit at the Equipment Workshop",
            "Use 50 each of Fabric, Rubber, Plastic and Alclad",
            "Aluminum Sheet. Equip in the body slot.",
        ),
        (
            "05     Carry 50 Iodine-Infused Filters",
            "Buy 5 packs for 5 coupons. Verify immunity.",
            "Turn back with at least 20 left. Leave earlier if",
        ),
    ]
):
    y = 0.758 - 0.134 * i
    label(0.51, y, title, white, 14, "bold")
    label(0.51, y - 0.035, a, gray, 12.5)
    label(0.51, y - 0.065, b, gray, 12.5)
    if i == 4:
        label(0.51, y - 0.093, "the exit takes over 4 min at peak radiation.", amber, 12.5)
    if i == 2:
        label(0.51, y - 0.093, "Casings and 500 Quickwire at the HUB.", gray, 12.5)
label(0.045, 0.09, "REPLENISHMENT    /    AFTER THE FIRST KIT", sea, 12, "bold")
label(
    0.045,
    0.051,
    "Use 25 extra Fabric and 100 Polymer Resin for polyester research. Make each iodine filter with 1 Gas Filter, 8 Quickwire and 1 Casing.",
    white,
    13,
)
fig.savefig(root / "P1-protection.png", dpi=130)
