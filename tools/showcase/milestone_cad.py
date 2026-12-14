"""Generate plan sheets and world-metre DXFs from reviewed save extractions.

No free-form save text is used. Geometry is approximate, from the viewer.
Usage: tools/planner/.venv/bin/python -I tools/showcase/milestone_cad.py STATE_DIRECTORY
"""

import argparse
import hashlib
import json
import math
import os
import subprocess
from pathlib import Path

import ezdxf
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import LineCollection, PolyCollection

HERE = Path(__file__).resolve().parent
# East, south, width in metres. Extent covers the subject in the dated save.
VIEWS = {
    "research-lot": (901, 926, 242, "Tier 9 frame and cooling supply"),
    "handoff": (666, -815, 428, "Original production floor"),
    "survey": (954, -802, 540, "Eastward expansion survey"),
    "early": (759, -899, 256, "Original freight approaches"),
    "products": (1014, -840, 188, "Hamburg receiving and stock"),
    "quartz": (1020, -830, 260, "Transfer yard and inbound belts"),
    "rail": (1146, -154, 2060, "Hamburg to Aluminum Works"),
    "aluminum": (1230, 530, 205, "Alumina and scrap processing"),
    "controls": (1040, -820, 166, "Hamburg dispatch"),
    "tier8": (680, -880, 200, "HUB and Space Elevator"),
    "advanced": (1250, 555, 248, "Aluminum dispatch and rail"),
    "g3": (612, -620, 144, "South power station"),
    "radio": (770, -584, 146, "Radio control foundations"),
    "startup": (770, -584, 120, "Radio control production"),
    "iron": (844, -700, 156, "Construction materials"),
    "elevator": (738, -684, 162, "Elevator assembly district"),
    "crude": (518, -96, 345, "Shore crossing and oil wells"),
    "sink": (1021, -800, 120, "Hamburg sorting and overflow"),
    "oil": (520, -148, 224, "Polymer and fuel branches"),
    "nitrogen": (901, 926, 242, "Cooling and frame production"),
    "rockets": (728, 783, 212, "Propulsion district"),
    "halfway": (1427, 134, 137, "Accelerator and power feeder"),
    "split-feeds": (922, 935, 306, "Nitrogen branches"),
    "cube-supply": (1438, 72, 166, "Cube and powder supply"),
    "glazing": (710, 814, 112, "Turbo motor building"),
    "access": (923, 876, 163, "Cooling hall and viaduct"),
    "pier": (769, 817, 238, "Propulsion service deck"),
    "reserve": (600, -825, 290, "HUB power and lake intake"),
    "coal8": (545, -997, 295, "Circuit 8 coal station"),
    "paid": (722, -902, 172, "Space Elevator and receiving lines"),
    "launch": (1002, -12, 2800, "Phase 4 production and freight network"),
}
PALETTE = {
    "Deck": "#dfe7ea",
    "Process": "#00766a",
    "Storage": "#5846a0",
    "Station": "#184c75",
    "Utility": "#b65f13",
    "Belt": "#549c9c",
    "Pipe": "#1672cc",
    "Rail": "#23334b",
    "Cable": "#e48c25",
}
LINE = {"belts": "Belt", "pipes": "Pipe", "rails": "Rail", "power": "Cable"}
INK = "#102c41"
MUTE = "#4a6573"


def extract(state, save):
    sha = save["sha"]
    source = state / "checkpoints" / (save["id"] + ".sav")
    if hashlib.sha256(source.read_bytes()).hexdigest() != sha:
        raise ValueError("Only approved inputs")
    out = state / "editions" / sha
    if not (out / "done").exists():
        (out / "tags").mkdir(exist_ok=True, parents=True)
        subprocess.run(
            [
                "node",
                HERE.parent / "viewer/extract.mjs",
                source,
                out,
                "--offline",
                "--no-tiles",
                "--data-only",
            ],
            check=True,
            env={**os.environ, "SF_TAGS_DIR": str(out / "tags")},
        )
        (out / "done").touch()
    world = json.loads((out / "world.json").read_bytes())
    assert len(world["prod"]["machines"]) == save["machines"]
    assert len(world["prod"]["containers"]) == save["bins"]
    return world


def shape(g):
    k = g["key"]
    if k.startswith("Build_Foundation_"):
        return "Deck"
    if not k.endswith("#0"):
        return None
    if g["cat"] in ("production", "extraction"):
        return "Process"
    if g["cat"] == "storage":
        return "Storage"
    if g["cat"] == "transport" or k.startswith(
        ("Build_TradingPost", "Build_SpaceElevator", "Build_ResourceSink_C")
    ):
        return "Station"
    if g["cat"] == "power" and "Pole" not in k:
        return "Utility"
    return None


def geometry(world, x, y, width):
    height = width * 0.77
    xmin, xmax = x - width / 2, x + width / 2
    ymin, ymax = y - height / 2, y + height / 2
    solids = {k: [] for k in PALETTE if k not in LINE.values()}
    segments = {}
    for g in world["groups"]:
        layer = shape(g)
        if not layer:
            continue
        w, h, d = np.array(g["size"]) / 2
        for a, b, z, qx, qy, qz, qw in np.array(g["inst"]).reshape(-1, 7):
            if not (xmin <= a <= xmax and ymin <= b <= ymax):
                continue
            t = math.atan2(2 * (qw * qz + qx * qy), 1 - 2 * (qy * qy + qz * qz))
            c, s = math.cos(t), math.sin(t)
            pts = [
                (a + u * c - v * s, b + u * s + v * c)
                for u, v in [(-w, -h), (w, -h), (w, h), (-w, h)]
            ]
            solids[layer].append((pts, z - d, z + d))
    for name, layer in LINE.items():
        r = np.array(world["lines"][name], dtype=float).reshape(-1, 2, 3)
        mask = (
            (r[:, :, 0].max(1) >= xmin)
            & (r[:, :, 0].min(1) <= xmax)
            & (r[:, :, 1].max(1) >= ymin)
            & (r[:, :, 1].min(1) <= ymax)
        )
        segments[layer] = r[mask]
    return solids, segments


def sheet(world, save, no, out):
    key = save["id"]
    x, y, width, title = VIEWS[key]
    solids, lines = geometry(world, x, y, width)
    doc = ezdxf.new("R2010")
    doc.units = 6
    ms = doc.modelspace()
    for layer, color in zip(PALETTE, [8, 3, 6, 5, 30, 4, 151, 7, 32], strict=True):
        doc.layers.add(layer, color=color)
    fig = plt.figure(figsize=(15.6, 9), facecolor="#f6f9fa")

    def text(a, b, s, sz=13, col=INK, weight="normal", **kw):
        fig.text(a, b, s, color=col, fontsize=sz, fontweight=weight, va="center", **kw)

    text(
        0.058,
        0.946,
        f"FACTORY DISPATCH     /     GA-{no:02}      •      SAVED WORLD",
        12,
        PALETTE["Process"],
        "bold",
    )
    text(0.058, 0.893, title, 24, INK, "bold")
    text(0.945, 0.928, "PLAN    /    N ↑", 16, INK, "bold", ha="right")
    text(0.945, 0.884, f"{width:g} m wide    ·    Grid in metres", 13, MUTE, ha="right")
    plan = fig.add_axes([0.065, 0.135, 0.54, 0.717])
    plan.set(
        xlim=(x - width / 2, x + width / 2),
        ylim=(y + 0.385 * width, y - 0.385 * width),
        aspect="equal",
    )
    plan.tick_params(colors=MUTE, labelsize=10)
    plan.grid(color="#d5dfe5", lw=0.6)
    plan.set_axisbelow(True)
    plan.set_xlabel("X   /   east", color=MUTE)
    plan.set_ylabel("Y   /   south", color=MUTE)
    plan.spines[:].set_color("#a8bfcd")
    for layer, parts in solids.items():
        for pts, z0, z1 in parts:
            ms.add_polyline3d(
                [(a, -b, z0) for a, b in pts], close=True, dxfattribs={"layer": layer}
            )
        if not parts:
            continue
        deck = layer == "Deck"
        plan.add_collection(
            PolyCollection(
                [p for p, _, _ in parts],
                facecolor=PALETTE[layer],
                edgecolor="#b2c7ce" if deck else INK,
                lw=0.35 if deck else 0.65,
                alpha=0.75 if deck else 0.87,
            )
        )
    for layer, segs in lines.items():
        for start, end in segs:
            ms.add_line(
                start * [1, -1, 1], end * [1, -1, 1], dxfattribs={"layer": layer}
            )
        plan.add_collection(
            LineCollection(
                segs[:, :, :2],
                colors=PALETTE[layer],
                linewidths={"Cable": 0.85, "Belt": 1.05, "Pipe": 1.7, "Rail": 2.2}[
                    layer
                ],
                alpha=0.84,
            )
        )
    text(0.635, 0.816, "01    /    EQUIPMENT IN VIEW", 14, INK, "bold")
    for j, (layer, name) in enumerate(
        [
            ("Process", "Production and extraction"),
            ("Storage", "Storage and tanks"),
            ("Utility", "Power equipment"),
            ("Station", "Stations and special buildings"),
            ("Deck", "Foundation tiles"),
        ]
    ):
        pos = 0.76 - 0.043 * j
        text(0.635, pos, "■", 16, PALETTE[layer])
        text(0.656, pos, name, 13, MUTE)
        text(0.94, pos, str(len(solids[layer])), 16, INK, "bold", ha="right")
    text(0.635, 0.536, "02    /    SUPPLY ROUTES", 14, INK, "bold")
    for j, (layer, name) in enumerate(
        [
            ("Belt", "Belts"),
            ("Pipe", "Pipes"),
            ("Rail", "Rail"),
            ("Cable", "Power lines"),
        ]
    ):
        a, b = 0.635 + 0.154 * (j % 2), 0.476 - 0.05 * (j // 2)
        text(a, b, "━━", 13, PALETTE[layer])
        text(a + 0.039, b, name, 13, MUTE)
    text(0.635, 0.346, "03    /    ELEVATION FROM THE SOUTH", 14, INK, "bold")
    elev = fig.add_axes([0.662, 0.145, 0.278, 0.156])
    for layer, parts in solids.items():
        boxes = [
            [(l, z0), (r, z0), (r, z1), (l, z1)]
            for p, z0, z1 in parts
            for l, r in [(min(t[0] for t in p), max(t[0] for t in p))]
        ]
        if boxes:
            elev.add_collection(
                PolyCollection(boxes, facecolor=PALETTE[layer], alpha=0.68)
            )
    for layer, segs in lines.items():
        if len(segs):
            elev.add_collection(
                LineCollection(segs[:, :, [0, 2]], colors=PALETTE[layer], lw=0.8)
            )
    elev.autoscale_view()
    elev.set_xlim(x - width / 2, x + width / 2)
    elev.set_ylabel("Z (m)", fontsize=9, color=MUTE)
    elev.tick_params(colors=MUTE, labelsize=9)
    elev.spines[:].set_color("#a8bfcd")
    text(
        0.058,
        0.043,
        "Saved positions with approximate equipment envelopes. Floors overlap in plan. Elevation uses a separate vertical scale.",
        11,
        MUTE,
    )
    text(0.945, 0.043, "REFERENCE ONLY", 11, PALETTE["Utility"], "bold", ha="right")
    dest = out / (key + ".dxf")
    assert len(ms) > 0
    doc.saveas(dest)
    check = ezdxf.readfile(dest)
    assert not check.audit().has_errors and len(check.modelspace()) == len(ms)
    fig.savefig(out / (key + ".png"), dpi=125)
    plt.close(fig)
    print(key, len(ms), {k: len(v) for k, v in solids.items()}, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("state", type=Path)
    p.add_argument("ids", nargs="*")
    args = p.parse_args()
    dst = args.state / "editions/cad"
    dst.mkdir(exist_ok=True, parents=True)
    for no, save in enumerate(json.loads((HERE / "saves.json").read_text()), 1):
        if args.ids and save["id"] not in args.ids:
            continue
        world = extract(args.state, save)
        sheet(world, save, no, dst)
        if save["id"] == "reserve":
            sheet(world, {"id": "coal8"}, "27B", dst)
