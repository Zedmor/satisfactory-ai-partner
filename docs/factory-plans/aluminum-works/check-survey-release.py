"""Verify the issued plant design and optionally its installed game blueprint pairs."""
import argparse
import base64
import csv
import hashlib
import json
import math
import re
import zipfile
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("survey", type=Path)
parser.add_argument("--installed", type=Path, help="Session's game blueprint directory")
parser.add_argument("--write-manifest", action="store_true")
args = parser.parse_args()
root = args.survey
register = json.loads((root / "project-map-data.json").read_bytes())
points = {p["id"]: p for p in register["points"]}
assert len(points) == len(register["points"])
def rows(name):
    with (root / name).open() as f:
        return list(csv.DictReader(f))

marker_rows = rows("project-markers.csv")
assert len(marker_rows) == len(points)
for r in marker_rows:
    point = points[r["ID"]]
    assert point["xyz"] == [float(r[f"Game {k} m"]) for k in "XYZ"]
    assert (point["label"],point["layer"]) == (r["Name"],r["Layer"])
tiles = rows("tile-stakes.csv")
for line, stake in [("A","LA"),("B","A1")]:
    nw = points[stake]["xyz"]
    assert len([r for r in tiles if r["Line"] == line]) == 20
    for r in [r for r in tiles if r["Line"] == line]:
        for axis,offset,origin in zip("XYZ",["Shed east m","Shed south m","Above slab m"],nw):
            assert math.isclose(float(r[f"World {axis} m"]),origin+float(r[offset]))
ports = rows("ports-world.csv")
gate = next(r for r in ports if r["Line"]=="A" and r["Socket"]=="RE-01-in-0")
assert [float(gate[f"World {k} m"]) for k in "XYZ"] == points["GATE"]["xyz"]
for name in ("aluminum-model","architecture-study"):
    html = (root / (name+".html")).read_bytes()
    match = re.search(rb'<script[^>]+id="asset"[^>]*>([^<]+)</script>',html)
    assert match and base64.b64decode(match[1]) == (root / (name+".glb")).read_bytes()
expected = {r["Blueprint"] for r in tiles}
pairs = []
for archive, count in [("process-shed-mk2.zip",20),("power-island-mk2.zip",6)]:
    with zipfile.ZipFile(root/archive) as z:
        items = {Path(n).name:n for n in z.namelist() if n.endswith((".sbp",".sbpcfg"))}
        stems = {Path(n).stem for n in items}
        assert len(items) == count*2 and len(stems) == count
        if archive.startswith("process"):
            assert expected == stems
        for stem in sorted(stems):
            for ext in (".sbp",".sbpcfg"):
                path = items[stem+ext]
                if args.installed:
                    assert (args.installed/(stem+ext)).read_bytes() == z.read(path)
            pairs.append(stem)
detail = {p["id"]: p for p in register["detailPoints"]}
assert len(detail) == len(register["detailPoints"])
for row in tiles:
    assert detail[row["Line"]+" "+row["Blueprint"]]["xyz"] == [float(row[f"World {k} m"]) for k in "XYZ"]
for row in ports:
    assert detail[row["Line"]+" "+row["Socket"]]["xyz"] == [float(row[f"World {k} m"]) for k in "XYZ"]
with zipfile.ZipFile(root/"editable-model.zip") as z:
    for kit in json.loads(z.read("renderer/kits.json")):
        for m in kit["floor"]["machines"]:
            assert detail[m["tag"]]["xyz"] == [round(v+m[k],3) for v,k in zip(kit["nw"],"xyz")]
paths = {r["id"]:r for r in register["paths"]}
vertices = rows("corridor-waypoints.csv")
assert {r["id"] for r in rows("corridors.csv")} == paths.keys()
for r in rows("corridors.csv"):
    key=r["id"]
    v=[[float(p["Game X m"]),float(p["Game Y m"])] for p in vertices if p["Route"]==key]
    assert paths[key]["xy"] == v
    assert (paths[key]["kind"]=="Ore fallback") == (key in ("B1","B2","B3","B4"))
files = ["project-map-data.json","project-markers.csv","project-map.html","project-map-terrain.webp",
         "corridors.csv","corridor-waypoints.csv","project-routes.dxf","design-basis.md","freight-release.md",
         "survey-atlas.pdf","district-survey.png","campus-setout.png","tile-stakes.csv","ports-world.csv","power-tile-stakes.csv","power-ports-world.csv",
         "process-shed-mk2.zip","power-island-mk2.zip","shed-cad.zip","architecture-field-overlay.dxf",
         "hamburg-stamped-setout.dxf","cad-field-notes.md","stage-procurement.csv","offline-gates.json",
         "aluminum-model.glb","aluminum-model.html","aluminum-model.png","architecture-study.glb",
         "architecture-study.html","architecture-elevation.png","editable-model.zip"]
manifest={"issue":"Hamburg terrace 02","markers":len(points),"engineering_detail_points":len(detail),"corridors":len(paths),"blueprint_pairs":len(pairs),
          "sha256":{name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in files}}
target=root/"release-manifest.json"
if args.write_manifest:
    target.write_text(json.dumps(manifest,indent=2)+"\n")
else:
    assert json.loads(target.read_bytes())==manifest, "Issued artifact hashes have changed"
print(f"Verified {len(points)} map points, {len(paths)} alignments, both embedded 3D models and {len(pairs)} blueprint pairs.")
