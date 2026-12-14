"""C4 field release, derived from the accepted saved placements."""

import json
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "planner/runs/c4"
commission = root / "commission"


def read(k):
    return json.loads((commission / (k + ".json")).read_text())


def xyz(v):
    return [v[a] / 100 for a in "xyz"]


def need(test):
    if not test:
        raise ValueError("C4 receipt mismatch")


report = read("c4-asbuilt")
need(report["checks"][0]["count"] == 250 and report["checks"][0]["maxErrorCm"] < 0.01)
labels = [
    "Cement",
    "SteelPlate",
    "HighSpeedWire",
    "IronPlate",
    "Wire",
    "Cable",
    "SteelPipe",
    "QuartzCrystal",
    "IronRod",
    "IronPlateReinforced",
    "Rotor",
    "SteelPlateReinforced",
    "CircuitBoardHighSpeed",
]
names = dict(
    zip(
        labels,
        [
            "Concrete",
            "Steel Beam",
            "Quickwire",
            "Iron Plate",
            "Wire",
            "Cable",
            "Steel Pipe",
            "Quartz Crystal",
            "Iron Rod",
            "Reinforced Iron Plate",
            "Rotor",
            "Encased Industrial Beam",
            "AI Limiter",
        ],
    )
)


def bom(cost):
    return {
        (
            "Portable Miner"
            if k == "BP_ItemDescriptorPortableMiner_C"
            else names[k[5:-2]]
        ): n
        for k, n in cost.items()
    }


estimate = commission / "estimate.json"
if not estimate.exists():
    estimate.write_bytes((root / "project.json").read_bytes())
pj = read("estimate")
site, link = pj["packages"]
(stage,) = pj["stages"]
installed = root / "installed"
installed.mkdir(exist_ok=True)
structure = {"members": [], "pads": []}
library, groups, files = [], [], []
paid = Counter()
for key, kind, size in [("works", "Steel pipe hall", [64, 24, 32])]:
    m = read(key)
    receipt = read("placed")
    need(
        m["cost"] == receipt["charged"]
        and m["name"] == receipt["stamp"]
        and receipt["pose"][:3] == m["origin"]
    )
    for ext in [".sbp", ".sbpcfg"]:
        target = root / (m["bp"] + ext)
        dest = installed / target.name
        if not dest.is_symlink():
            dest.symlink_to("../" + m["bp"] + ext)
        need(dest.resolve() == target)
    files.append(m["bp"] + ".sbp")
    cost = bom(m["cost"])
    paid.update(cost)
    for k, rows in structure.items():
        rows.extend(m.get(k, []))
    ident = f"B{len(library) + 1:02d}"
    library.append(
        {
            "id": ident,
            "name": m["name"],
            "file": m["name"] + ".sbp",
            "kind": kind,
            "sizeM": size,
            "placements": 1,
            "uses": [{"site": site["id"], "tiles": [key], "placements": 1}],
            "bom": cost,
        }
    )
    groups.append({"id": ident, "name": m["name"], "count": 1, "tiles": [key]})
need(report["checks"][0]["proxy"] == receipt["proxy"])
(w,) = report["wires"]
need(w["src"].endswith("2146222190") and w["dst"].endswith("2146579298"))
pts = list(map(xyz, w["sockets"]))
total = bom(report["total"])
need(paid + Counter(bom(w["charged"])) == total)
pj["library"] = {
    "blueprints": 1,
    "placements": 1,
    "dir": "installed",
    "list": library,
    "bom": dict(paid),
    "note": "Installed combined kit from four Mk.2 design tiles. Use the project builder at the recorded anchor. Oversized for a vanilla Mk.2 designer.",
}
link.update(
    points=pts,
    ends=pts,
    fieldRoute=True,
    existing=True,
    what="Circuit 8 to C4",
    lengthM=round(w["length"], 3),
    bom=bom(w["charged"]),
    bomSource="One installed span",
    handBuilt=w["src"],
)
pj["meta"]["save"].update(file=report["source"], saved=report["saved"])
pj["meta"]["name"] = "C4 · North pipe hall · Installed"
site.update(
    tiles=1,
    glazingDeferred=True,
    bom=dict(paid),
    blueprints=groups,
    bomSource="Paid kit excluding field feeder",
    what="3 constructors for 60 Steel Pipe/min at full feed",
    serviceWalk=structure,
    powerMW=14,
)
site["files"]["blueprints"] = files
site.pop("fill", None)
site["asBuilt"]["note"] = (
    "Anchor (608, −1112, 106), yaw 0°. Floor +128 m. Ten surveyed pier bases. Eighteen louver bars replace six windows. 250 components verified in save."
)
site["fieldNote"] = (
    "Worker transfers between buildings. No intersite belt. Heavy frames first, full surplus stacks to HM-1. Keep permanent access on the punch list."
)
for img in ("C4.png", "C4.dxf"):
    need((root / "site-cad" / img).is_file())
    site["files"]["drawings" if img.endswith(".png") else "dxf"].insert(
        0, "site-cad/" + img
    )
    if img.endswith(".png"):
        pj["siteDrawings"] = ["site-cad/" + img]
pj["bom"].update(
    total=total,
    items=len(total),
    note="Game charges including three Cable for the field connection.",
)
pj["summary"].update(tiles=1, handPlaced=1)
note = "Circuit 8 from pole 2146222190. Allow 12 MW for constructors and 2 MW for lighting. The 40 MW branch budget is a planning assumption."
power = pj["summary"]["power"]
power["demandMW"].update({"Lighting allowance": 2})
power.update(
    tieIn=pts[0],
    totalDemandMW=14,
    withSwitchedMW=14,
    requiredMW=17.5,
    marginPct=round(100 * (40 / 17.5 - 1), 2),
    note=note,
)
pj["summary"]["grid"]["note"] = note
pj["summary"]["gates"]["G0 master plan"]["warnings"] = [note]
stage.update(
    bom=total,
    cumulative=total,
    stock={
        "covered": True,
        "short": {},
        "forCrafts": {},
        "eta": {},
        "inMachines": {},
        "crafts": [],
        "mine": [],
        "note": "Installed components paid in game",
    },
)
stage["power"].update(demandMW=14, note=note, grid=pj["summary"]["grid"])
dock = site["docks"]["input"][0]
dock.update(
    stock=0,
    note="90 ingots/min at design rate. Four north foundries. Take 90–100 when raw inputs are ≥65 each. Keep ≥145 ingots in the other three. Two backup sources require ≥95 each of ore, coal, output and original pipe line input.",
)
site["facts"]["external"][dock["item"]].update(note=dock["note"], stock=0)
for t in site["tasks"] + stage["tasks"]:
    t.pop("check", None)
    t.update(amount=0, text=dock["note"], note=site["fieldNote"])
(root / "project.json").write_text(json.dumps(pj, indent=1, ensure_ascii=False) + "\n")
(root / "project.md").write_text(
    "# C4 North pipe hall\n\n"
    + site["asBuilt"]["note"]
    + "\n\n"
    + site["fieldNote"]
    + "\n\n"
    + dock["note"]
    + "\n\n"
    + note
    + "\n\n## Paid material cost\n\n"
    + "\n".join(f"- {k} × {n}" for k, n in sorted(total.items()))
    + "\n"
)
