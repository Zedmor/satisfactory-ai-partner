"""Four-hall glazing schedule. Run in the planner environment after phase4-glazing.mjs."""

import argparse
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import ezdxf
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

root = Path(__file__).resolve().parents[1] / "planner/runs/phase4/glazing"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "--installed",
    action="store_true",
    help="Issue the verified as-built drawing without construction files",
)
installed = parser.parse_args().installed
stem = "G-01-asbuilt" if installed else "G-01"
data = json.loads((root / ("asbuilt.json" if installed else "infill.json")).read_text())
halls = data["halls"]
total = sum(h["panels"] for h in halls)
assert total * 2 == sum(h["cost"]["Desc_Silica_C"] for h in halls)
if installed:
    assert [(h["site"], h["panels"]) for h in halls] == [
        ("T1", 41),
        ("T2", 40),
        ("N3", 54),
        ("C7", 10),
    ]
    assert all(h["placement"]["charged"] == h["cost"] for h in halls)
doc = ezdxf.new("R2010", setup=True)
doc.units = ezdxf.units.M
model = doc.modelspace()
palette = {
    "WINDOW": "#5de0cf",
    "SHELL": "#526b83",
    "GATE": "#f9b958",
    "CAP": "#a6bcd1",
    "NOTES": "#e2ebf2",
}
for key, color in zip(palette, [4, 9, 30, 8, 7], strict=True):
    doc.layers.add(key, color=color)
bg = "#0b1722"
fig = plt.figure(figsize=(20, 11.25), facecolor=bg)
ax = fig.add_axes([0, 0, 1, 1])
ax.set(xlim=(0, 440), ylim=(0, 247.5))
ax.axis("off")


def text(x, y, s, size=13, color="NOTES", weight="normal"):
    ax.text(x, y, s, size=size, color=palette[color], weight=weight, va="baseline")
    model.add_text(s, height=size * 0.21, dxfattribs={"layer": "NOTES"}).set_placement(
        (x, y)
    )


def panel(x, y, w, h, layer):
    ax.add_patch(
        Rectangle((x, y), w, h, facecolor=palette[layer], edgecolor=bg, lw=0.7)
    )
    model.add_lwpolyline(
        [(x, y), (x + w, y), (x + w, y + h), (x, y + h)],
        close=True,
        dxfattribs={"layer": layer},
    )


text(
    12,
    233,
    "PHASE 04     /     ARCHITECTURE                                         G-01     /     "
    + ("AS BUILT" if installed else "FOR FIELD REVIEW"),
    15,
    "GATE",
    "bold",
)
text(
    12,
    217,
    "Windows in four production halls" if installed else "Closing the factory walls",
    32,
    weight="bold",
)
text(
    12,
    207,
    "Exterior elevations in metres     /     Each bay spans 8 m. Blank areas stay open for services.",
    15,
    "CAP",
)
text(343, 231, str(total) + " panels", 24, "WINDOW", "bold")
text(343, 218, str(total * 2) + " silica", 20, weight="bold")
text(
    343,
    207,
    "Paid and verified in save" if installed else "Four separate blueprints",
    14,
    "CAP",
)
for x, tag in [
    (12, "NORTH"),
    (143, "SOUTH"),
    (273, "EAST"),
    (331, "WEST"),
    (390, "FITTED" if installed else "ORDER"),
]:
    text(x, 192, tag, 13, "CAP", "bold")
for index, hall in enumerate(halls):
    y = 153 - index * 36
    site = hall["site"]
    name = {
        "T1": "Turbo motors",
        "T2": "Rocket assembly",
        "N3": "Cooling systems",
        "C7": "Pressure conversion cubes",
    }[site]
    text(12, y + 21, site + "    /    " + name, 16, weight="bold")
    text(
        143,
        y + 21,
        "Floor centre    " + ",  ".join(map(str, hall["origin"])) + " m",
        13,
        "CAP",
    )
    count = 0
    for edge, x in zip("NSEW", [12, 143, 273, 331], strict=True):
        width = 8 * hall["dims"][int(edge in "EW")]
        ax.plot([x, x + width], [y - 0.3, y - 0.3], color=palette["CAP"], lw=0.75)
        # Looking at each face from outdoors. North and east face the
        # viewer with world X and Y respectively running right to left.
        for bay in hall["elevations"]:
            if bay["side"] != edge:
                continue
            u = x + width / 2 + bay["along"] * (-1 if edge in "NE" else 1) - 4
            layer = (
                "WINDOW"
                if bay["window"]
                else "GATE"
                if "Gate" in bay["kind"]
                else "CAP"
                if "8x1" in bay["kind"]
                else "SHELL"
            )
            assert x <= u <= x + width - 8
            h = 1 if layer == "CAP" else 4
            v = y + bay["z"]
            panel(u, v, 8, h, layer)
            if layer == "WINDOW":
                count += 1
                ax.plot([u + 0.6, u + 7.4], [v + 2, v + 2], color=bg, lw=1)
                model.add_line(
                    (u + 0.6, v + 0.5),
                    (u + 7.4, v + 3.5),
                    dxfattribs={"layer": "WINDOW"},
                )
    assert count == hall["panels"]
    text(390, y + 10, str(count) + " windows", 14, "WINDOW", "bold")
    text(390, y + 2, str(count * 2) + " silica", 14)
for x, key, title in [
    (12, "WINDOW", "Installed window" if installed else "Proposed window"),
    (113, "SHELL", "Existing wall"),
    (199, "GATE", "Keep gate clear"),
    (300, "CAP", "Steel trim"),
]:
    panel(x, 28, 6, 4, key)
    text(x + 9, 28, title, 13)
text(
    12,
    15,
    "All four sets are installed. Do not place the blueprints again. Access stairs and service connections are outside this drawing."
    if installed
    else "Confirm the placement preview and check pipes, cables and access before fitting. Keep the aluminum silica supply intact.",
    14,
)
text(
    12,
    6,
    ("Verified save    /    " if installed else "Verified shell geometry    /    ")
    + data["hash"][:12]
    + "     •     World coordinates, east X and south Y     •     Yaw 0°",
    12,
    "CAP",
)
assert not doc.audit().errors
doc.saveas(root / f"{stem}.dxf")
assert not ezdxf.readfile(root / f"{stem}.dxf").audit().errors
fig.savefig(root / f"{stem}.png", dpi=120)
fig.savefig(root / f"{stem}.pdf")
if installed:
    raise SystemExit(0)
with ZipFile(root / "G-01-review.zip", "w", ZIP_DEFLATED) as archive:
    for key in ["G-01.pdf", "G-01.dxf", "G-01.png", "infill.json"]:
        archive.write(root / key, key)
    for hall in halls:
        for ext in [".sbp", ".sbpcfg"]:
            key = hall["name"] + ext
            archive.write(root / key, key)
