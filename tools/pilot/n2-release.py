"""N2 field release, derived from the accepted saved placements."""

import json
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "planner/runs/n2"
commission = root / "commission"


def read(k):
    return json.loads((commission / (k + ".json")).read_text())


def xyz(v):
    return [v[a] / 100 for a in "xyz"]


def need(test):
    if not test:
        raise ValueError("N2 receipt mismatch")


report = read("n2-asbuilt")
assert report["checks"][0]["count"] == 369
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
    "CopperSheet",
    "AluminumCasing",
    "Computer",
    "ModularFrame",
    "ModularFrameHeavy",
    "Motor",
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
            "Copper Sheet",
            "Aluminum Casing",
            "Computer",
            "Modular Frame",
            "Heavy Modular Frame",
            "Motor",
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
parts = [("works", "Fused frames", [72, 48, 44])]
if len(report["checks"]) == 2:
    parts.append(("header", "Nitrogen stack", [16, 16, 36]))
gas = {"lines": [], "tanks": [], "decks": []}
for key, kind, size in parts:
    m = read(key)
    receipt = read("placed" if key == "works" else "placed-header")
    need(m["cost"] == receipt["charged"] and m["name"] == receipt["stamp"])
    gas["lines"].append(m["line"])
    if key == "header":
        gas["tanks"] = [r["xyz"] for r in m["roots"] if "StorageTank" in r["kind"]]
        gas["decks"] = [r["xyz"] for r in m["roots"] if "Foundation" in r["kind"]]
    for ext in [".sbp", ".sbpcfg"]:
        target = root / (m["bp"] + ext)
        dest = installed / target.name
        if not dest.is_symlink():
            dest.symlink_to("../" + m["bp"] + ext)
        need(dest.resolve() == target)
    files.append(m["bp"] + ".sbp")
    cost = bom(m["cost"])
    paid.update(cost)
    for k, group in structure.items():
        group.extend(m.get(k, []))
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
count = len(parts)
pj["library"] = {
    "blueprints": count,
    "placements": count,
    "dir": "installed",
    "list": library,
    "bom": dict(paid),
    "note": "Installed stamps. External utility connections are field work.",
}
w = report["wires"][0]
feed = list(reversed(list(map(xyz, w["sockets"]))))
link.update(
    points=feed,
    ends=feed,
    fieldRoute=True,
    existing=True,
    what="N1 tower to N2",
    lengthM=round(w["length"], 2),
    bom={"Cable": 3},
    bomSource="Saved feeder",
    handBuilt="Circuit 3 via N1",
)
pj["meta"]["save"].update(file=report["source"], saved=report["saved"])
pj["meta"]["name"] = "N2 · Fused frames · Commissioning"
for j in report.get("joints", []):
    gas["lines"].append(j["path"])

site.update(
    tiles=count,
    glazingDeferred=True,
    bom=dict(paid),
    blueprints=groups,
    bomSource="Installed stamps",
    serviceWalk=structure,
    gas=gas,
)
site["files"]["blueprints"] = files
site.pop("fill", None)
site["asBuilt"]["note"] = (
    "Installed at +120 m, yaw 180°. The field sheet and installed stamps supersede tile setout."
)
site["fieldNote"] = (
    "Commissioning. Gas pipe connections verified in save "
    + str(len(report.get("joints", [])))
    + "/2. Glazing and permanent access outstanding."
)
for img in ("N2.png", "N2.dxf"):
    if (root / "site-cad" / img).is_file():
        site["files"]["drawings" if img.endswith(".png") else "dxf"].insert(
            0, "site-cad/" + img
        )
        if img.endswith(".png"):
            pj["siteDrawings"].insert(0, "site-cad/" + img)
if len(report.get("joints", [])) == 2:
    # Supersede unbuilt fill instructions only after verifying the field receipts.
    assert (
        sum(read(k)["moved"] for k in ("startup-frames", "frames-2", "frames-3")) == 30
    )
    moves = [
        json.loads(l) for l in (commission / "materials.jsonl").read_text().splitlines()
    ]
    assert (
        sum(
            r["moved"]
            for _, q, r in moves
            if q.get("store")
            and q["target"].endswith("2146934710")
            and q["item"] == "Desc_AluminumCasing_C"
        )
        == 1500
    )
    for dock, text in zip(
        site["docks"]["input"],
        [
            "1,500 delivered. Reorder from HM-1 with 1,500 retained in the source bay.",
            "30 delivered. Reorder ten from a full ACU inlet, returning 40 to the machine.",
            "Well 40 via the external buffer stack to ST-104. ST-103 riser held in reserve.",
        ],
    ):
        dock["note"] = text
        site["facts"]["external"][dock["item"]]["note"] = text
    for task in site["tasks"] + stage["tasks"]:
        if task.get("kind") == "fill":
            task.pop("check", None)
            task.update(amount=0, text="Verify sustained delivery of " + task["item"])
    site["bom"]["Copper Sheet"] += sum(r["paid"] for r in report["joints"])
    site["bomSource"] = "Installed stamps and both pipe connections"
total = bom(report["total"])
pj["bom"].update(
    total=total,
    items=len(total),
    note="Saved install, excluding permanent access and glazing.",
)
pj["summary"].update(tiles=count, handPlaced=1 + len(report.get("joints", [])))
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
        "note": "Paid in game",
    },
)
note = pj["summary"]["power"]["note"]
(root / "project.json").write_text(json.dumps(pj, indent=1, ensure_ascii=False) + "\n")
(root / "project.md").write_text(
    "# N2 Fused Modular Frames\n\n"
    + site["asBuilt"]["note"]
    + "\n\n"
    + site["fieldNote"]
    + "\n\n"
    + note
    + "\n\n## Net material cost\n\n"
    + "\n".join(f"- {k} × {n}" for k, n in sorted(total.items()))
    + "\n"
)
