"""Installed N2. Use the saved placement release for both the field sheet and CAD."""

import json
from pathlib import Path

import ezdxf
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

root = Path(__file__).resolve().parents[1] / "planner/runs/n2"
out = root / "site-cad"
out.mkdir(exist_ok=True)
project = json.loads((root / "project.json").read_text())
hall = json.loads((root / "commission/works.json").read_text())
site, grid = project["packages"]
bg, ink, muted, mint, gold, blue = (
    "#091826",
    "#eaf3fb",
    "#99b9ce",
    "#54e2b5",
    "#ffc26b",
    "#62c9ff",
)
fig = plt.figure(figsize=(16, 10), facecolor=bg)
ax = fig.add_axes([0.035, 0.257, 0.93, 0.612], aspect="equal")
ax.set(xlim=(811, 943), ylim=(-1007, -939))
ax.axis("off")
doc = ezdxf.new("R2010", units=ezdxf.units.M)
space = doc.modelspace()
for name, color in [
    ("BASE", 8),
    ("PORTAL", 4),
    ("PLANT", 3),
    ("DOCK", 5),
    ("NITROGEN", 30),
    ("N1-POWER", 2),
    ("NOTES", 7),
]:
    doc.layers.add(name, color=color)


def trace(layer, pts, color, lw=1, *, fill=None):
    # Keep 3D centre lines in CAD. Game Y increases south.
    xy = [(x, -y, z) for x, y, z in pts]
    space.add_polyline3d(xy, dxfattribs={"layer": layer})
    x, y, _ = zip(*xy)
    if fill:
        ax.fill(x, y, color=fill, zorder=0)
    ax.plot(x, y, c=color, lw=lw, solid_capstyle="round")


def mark(layer, point, w, h, color, face):
    x, y, z = point
    trace(
        layer,
        [
            (x + i * w / 2, y + j * h / 2, z)
            for i, j in ((1, 1), (1, -1), (-1, -1), (-1, 1), (1, 1))
        ],
        color,
        fill=face,
    )


def note(x, y, s, color=ink, sz=9):
    ax.text(x, y, s, fontsize=sz, c=color, va="center", weight="bold")
    space.add_text(
        s, height=sz * 0.105, dxfattribs={"layer": "NOTES", "insert": (x, y, 120)}
    )


def heading(x, y, s, color=ink, sz=11):
    fig.text(x, y, s, fontsize=sz, color=color, va="center", weight="bold")


heading(0.05, 0.946, "N2   /   Fused Modular Frames", sz=25)
heading(
    0.05,
    0.896,
    "FIELD RECORD     /     "
    + project["meta"]["save"]["saved"][:16].replace("T", " ")
    + " UTC     /     WORLD METRES     /     NORTH UP",
    muted,
)
heading(0.766, 0.943, "IN COMMISSIONING", gold, 15)
heading(0.766, 0.898, "CIRCUIT 3    /    N1 TOWER", muted)
mark("PORTAL", (896, 964, 120), 72, 40, blue, "#112e40")
for p in site["serviceWalk"]["pads"]:
    mark("BASE", p["center"], 3, 3, muted, "#233948")
for q in site["serviceWalk"]["members"]:
    space.add_line(
        *[(x, -y, z) for x, y, z in (q["p"], q["q"])], dxfattribs={"layer": "PORTAL"}
    )
bins = [r["xyz"] for r in hall["roots"] if "StorageContainer" in r["kind"]]
assert len(bins) == 3
for p, t in zip(bins, ("101", "102", "105")):
    mark("DOCK", p, 5, 10, blue, "#16384b")
    note(p[0] - 1.6, -p[1], t)
for r in hall["roots"]:
    if "StorageTank" in r["kind"]:
        mark("PLANT", r["xyz"], 4.5, 5, mint, "#18433e")
for p in site["gas"]["decks"]:
    mark("PLANT", p, 8, 8, mint, "#18433e")
mark("PLANT", (912.5, 968.5, 120), 17, 14, mint, "#18433e")
note(906, -968, "BLENDER", mint, 11)
note(865, -956, "105    /    TO DISPATCH", blue)
note(886, -956, "102 + 101    /    INPUTS", blue)
note(865, -950, "N2    /    72 x 40 m      +120     /     180 deg", ink, 13)
for i, line in enumerate(site["gas"]["lines"]):
    trace("NITROGEN", line, muted if i == 0 else mint, 2)
trace("N1-POWER", grid["points"], gold, 2)
note(815, -945, "01    /    Design duty", ink, 15)
for i, t in enumerate(
    [
        "101    Aluminum Casing   50/min",
        "102    Heavy Frame   1/min",
        "103 + 104    Nitrogen   25 m³/min",
        "105    Fused Frame   1/min",
    ]
):
    note(815, -951 - 4 * i, t, blue)
note(815, -993, "N1   /   72.6 m feeder", gold)
note(889, -990, "Gas connections verified in save", mint)
note(
    889,
    -995,
    str(max(0, len(site["gas"]["lines"]) - 2)) + " of 2 field joints",
    ink,
    12,
)
fig.add_artist(
    Rectangle((0.05, 0.252), 0.90, 0.001, transform=fig.transFigure, color="#355365")
)
for x, title, lines, color in [
    (
        0.05,
        "02   /   Shared production",
        (
            "150 frames for milestone research",
            "250 frames for 250 rockets",
            "100 frames for 100 pressure cubes",
        ),
        mint,
    ),
    (
        0.356,
        "03   /   Utilities",
        (
            "Circuit 3 via N1 tower",
            "Check reserve under sustained load",
            "Original riser held in reserve",
        ),
        blue,
    ),
    (
        0.679,
        "04   /   Acceptance",
        (
            "Verify sustained ST-105 dispatch",
            "Prove automatic restocking under load",
            "Finish access, guards and glazing",
        ),
        gold,
    ),
]:
    heading(x, 0.209, title, color, 15)
    for i, line in enumerate(lines):
        heading(x, 0.158 - 0.037 * i, line, muted, 10)
fig.savefig(out / "N2.png", dpi=145)
plt.close(fig)
doc.saveas(out / "N2.dxf")
assert not ezdxf.readfile(out / "N2.dxf").audit().errors
