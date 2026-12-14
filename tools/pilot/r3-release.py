"""R3 field release, derived from the accepted saved placements."""

import itertools
import json
import math
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "planner/runs/r3"
commission = root / "commission"


def read(k):
    return json.loads((commission / (k + ".json")).read_text())


def xyz(v):
    return [v[a] / 100 for a in "xyz"]


def need(test):
    if not test:
        raise ValueError("R3 receipt mismatch")


report = read("r3-asbuilt")
need(report["checks"][0]["count"] == 488 and report["checks"][0]["maxErrorCm"] < 0.01)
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
for key, kind, size in [("works", "Circuit board hall", [124, 32, 31])]:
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
need(w["src"].endswith("2146348435") and w["dst"].endswith("2146483748"))
pts = m["route"]
need(pts[:2] == list(map(xyz, w["sockets"])))
structure["members"] = [r for r in m["members"] if r["role"] in ("louver", "bracket")]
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
    ends=[pts[0], pts[-1]],
    fieldRoute=True,
    existing=True,
    what="Circuit 3 via the R2 west pole",
    title="R2 to R3 west feeder",
    lengthM=round(sum(math.dist(a, b) for a, b in itertools.pairwise(pts)), 3),
    bom=bom(w["charged"]),
    bomSource="One installed span",
    handBuilt=w["src"],
)
pj["meta"]["save"].update(file=report["source"], saved=report["saved"])
pj["meta"]["name"] = "R3 · Hamburg circuit board hall · Installed"
site.update(
    tiles=1,
    glazingDeferred=True,
    issuedWalls=True,
    bom=dict(paid),
    blueprints=groups,
    bomSource="Paid kit excluding field feeder",
    what="Three assemblers produce 20 boards/min at 88.89% clock",
    serviceWalk=structure,
    powerMW=40.52,
)
site["files"]["blueprints"] = files
site.pop("fill", None)
site["asBuilt"]["note"] = (
    "Single combined placement at (742, −688, 157), yaw 0°. R2 roof +171 m, R3 floor +176 m. East stair from +158 m. Closed four exposed gates. 488 parts checked against the save."
)
site["fieldNote"] = (
    "Buffered operation. The worker transfers sheets from HM-1 and plastic from O2. Keep 3,000 sheets and 1,400 plastic for other lines. Long-term feed capacity and a walk of the east stair remain open."
)
for img in ("R3.png", "R3.dxf"):
    need((root / "site-cad" / img).is_file())
    site["files"]["drawings" if img.endswith(".png") else "dxf"].insert(
        0, "site-cad/" + img
    )
    if img.endswith(".png"):
        pj["siteDrawings"] = ["site-cad/" + img]
pj["bom"].update(
    total=total,
    items=len(total),
    note="Game charges including one Cable for the field connection.",
)
pj["summary"].update(tiles=1, handPlaced=1)
note = "Circuit 3 from pole 2146348435. Allow 38.52 MW for assemblers and 2 MW lighting. Allow 50.65 MW with 25% margin. The 75 MW branch budget is a planning assumption."
power = pj["summary"]["power"]
power["demandMW"].update({"Lighting allowance": 2})
power.update(
    tieIn=pts[0],
    totalDemandMW=40.52,
    withSwitchedMW=40.52,
    requiredMW=50.65,
    marginPct=round(100 * (75 / 50.65 - 1), 2),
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
stage["power"].update(demandMW=40.52, note=note, grid=pj["summary"]["grid"])
notes = {
    "Plastic": "O2 ST-102 via inventory worker. 80/min. Leave 1,400 plastic at O2 for priority loads.",
    "Copper Sheet": "HM-1 via inventory worker. 40/min. Leave 3,000 sheets in the source bin.",
}
for dock in site["docks"]["input"]:
    item = dock["item"]
    dock.update(stock=0, note=notes[item])
    site["facts"]["external"][item].update(note=notes[item], stock=0)
for task in site["tasks"] + stage["tasks"]:
    task.pop("check", None)
    task.update(amount=0, text=notes[task["item"]], note=site["fieldNote"])
(root / "project.json").write_text(json.dumps(pj, indent=1, ensure_ascii=False) + "\n")
(root / "project.md").write_text(
    "# R3 Hamburg circuit board hall\n\n"
    + site["asBuilt"]["note"]
    + "\n\n"
    + site["fieldNote"]
    + "\n\n"
    + "\n\n".join(notes.values())
    + "\n\n"
    + note
    + "\n\n## Paid material cost\n\n"
    + "\n".join(f"- {k} × {n}" for k, n in sorted(total.items()))
    + "\n"
)
