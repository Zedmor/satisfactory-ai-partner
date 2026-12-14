"""Reuse local Three.js renderer with published layers and generated relief textures."""

import hashlib
import io
import json
import re
from pathlib import Path

import numpy as np
from cloud import STATE
from PIL import Image

VIEW = Path(__file__).resolve().parents[1] / "viewer"
DATA = VIEW / "runs/test"
AREAS = {
    "o2": "oil",
    "o2b": "oil",
    "t1-propulsion": "t1",
    "c8-accelerator": "c8",
    "c7-cubes": "c7",
    "c6-powder": "c6",
    "c5-sheets": "c5",
}


def select(row, keys):
    return {k: row[k] for k in keys.split() if k in row}


def world_data(raw):
    world = select(raw, "lines lineInfo waterLevels")
    world["meta"] = dict(
        session="Factory",
        **select(
            raw["meta"], "saved play tier designer spaceElevator power hub baseExtent"
        ),
    )
    world["map"] = dict(
        credit="Factory Dispatch · elevation contours",
        **select(raw["map"], "west east north south"),
    )
    world["groups"] = []
    for g in raw["groups"]:
        if g["cat"] == "player":
            if g is not raw["groups"][-1]:
                raise ValueError("Unexpected player group ordering")
            continue
        # Never forward free-form sign captions, even for a familiar building.
        world["groups"].append(
            dict(
                info=[g["label"]] * g["n"],
                **select(g, "key label cat color shape size inst n"),
            )
        )
    world["nodes"] = [select(n, "item purity kind used at") for n in raw["nodes"]]
    world["labels"] = []
    for label in raw["labels"]:
        text = label["text"]
        if text.startswith("🚉"):
            text = "Rail station"
        if text.startswith("🚚"):
            text = "Truck station"
        if text in (
            "HUB",
            "Space Elevator",
            "MAM",
            "AWESOME Sink",
            "Rail station",
            "Truck station",
        ) or label.get("factory"):
            world["labels"].append(dict(text=text, **select(label, "at prio factory")))
    fields = {
        "machines": "ref tag top name kind recipe util clock state network in out buffer factory at",
        "balance": "item unit madeMax madeNow usedMax usedNow makers users netNow sink",
        "factories": "id name recipes products inputs center util n",
        "containers": "ref tag top name items at",
        "totals": "item stored inMachines places",
        "networks": "id fluid supply demand short pipes machines",
        "others": "ref tag top name cat at",
    }
    world["prod"] = {
        k: [select(row, keys) for row in raw["prod"][k]] for k, keys in fields.items()
    }
    world["prod"]["power"] = raw["prod"]["power"]
    return world


def terrain(files, encode):
    meta = json.loads((DATA / "terrain.json").read_text())
    meta["source"] = "survey heights · approximate"
    tiles = {}
    for key, m in [("world", meta), ("base", meta["base"])]:
        name = "terrain" + ("-base" if key == "base" else "") + ".bin"
        z = np.fromfile(DATA / name, dtype="<f4").reshape(m["ny"], m["nx"])
        # Rebuild raster from numeric samples and colour contours locally.
        if not np.isfinite(z).all():
            raise ValueError("Invalid terrain")
        z = np.round(z, 1)
        files["data/" + name] = z.tobytes()
        a = np.clip((z + 30) / 350, 0, 1)[:, :, None]
        rgb = np.array([39, 64, 69]) * (1 - a) + np.array([154, 161, 127]) * a
        rgb[z < -15] = [46, 93, 120]
        rgb[np.floor(z / 20) != np.floor(np.roll(z, 1, axis=0) / 20)] *= 1.22
        buf = io.BytesIO()
        Image.fromarray(rgb.astype("uint8")).save(buf, format="PNG")
        path = key + ".png"
        files["data/" + path] = buf.getvalue()
        tiles[key] = dict(image=path, **select(m, "west east north south"))
    files["data/terrain.json"] = encode(meta)
    files["data/tiles.json"] = encode(tiles)


def scene(files, images, approved, encode):
    world = world_data(json.loads((DATA / "world.json").read_text()))
    files["data/world.json"] = encode(world)
    terrain(files, encode)
    for path in ["build/three.module.js", "build/three.core.js", "LICENSE"] + [
        "examples/jsm/" + v + ".js"
        for v in (
            "controls/MapControls",
            "controls/OrbitControls",
            "lines/LineSegments2",
            "lines/LineSegmentsGeometry",
            "lines/LineMaterial",
            "renderers/CSS2DRenderer",
        )
    ]:
        files["vendor/three/" + path] = (
            VIEW / "node_modules/three" / path
        ).read_bytes()
    for key in ["index.html", "main.js", "plans.js", "preview.css", "preview.js"]:
        s = (VIEW / "web" / key).read_text()
        if key == "index.html":
            s = s.replace(
                "</style>",
                """@media(max-width:750px){
              #panel{top:auto;left:4px;bottom:4px;width:calc(100% - 8px);max-height:39vh}
              #card{left:4px;top:4px;width:calc(100% - 8px);max-height:42vh}
              #compass{bottom:41vh;width:56px;height:56px}
              #credit,#sub{display:none} #head h1{display:none} #head{padding:6px}
              #tip{max-width:85vw} #tabs button{padding:5px 1px;font-size:11px}
            }</style>""",
            )
            s = re.sub(
                r'<div id="hmGuide".*?<h2>Layers',
                '<div id="hmGuide" hidden></div><h2>Layers',
                s,
                flags=re.DOTALL,
            )
            s = s.replace('id="goMe"', 'hidden id="goMe"').replace(
                "Terrain with map imagery", "Survey relief"
            )
            s = s.replace(
                '<div id="head">',
                '<div id="head"><a style="color:#ffba54" href="/">← Factory Dispatch</a>',
            )
        if key == "main.js":
            s = (
                s[: s.index("Promise.all(['svg','dxf']")]
                + s[s.index("$('goMap').onclick") :]
            )
        if key == "plans.js":
            s = (
                s[: s.index("  function studyPanel")]
                + s[s.index("  function fieldPanel") :]
            )
            s = re.sub(
                r"const file = \(st, f\) => .*?;", 'const file = (st, f) => "/"+f;', s
            )
            s = s.replace("endsWith('.png')", "endsWith('.webp')")
        if "localhost" in s:
            raise ValueError("Local link in public map")
        files["map.html" if key == "index.html" else "web/" + key] = s.encode()
    listing = []
    cache = STATE / "plans"
    cache.mkdir(exist_ok=True)
    for name, sha in approved.items():
        current = DATA / "plans" / name / "plan.json"
        reviewed = cache / (sha + ".json")
        data = reviewed.read_bytes() if reviewed.exists() else current.read_bytes()
        if hashlib.sha256(data).hexdigest() != sha:
            raise ValueError("Recheck changed plan " + name)
        if not reviewed.exists():
            reviewed.write_bytes(data)
        plan = json.loads(data)
        for sub in ["save", "fieldSave"]:
            plan["meta"].pop(sub, None)
        plan.pop("fieldChecks", None)
        plan.pop("library", None)
        area = AREAS.get(name, name)
        pics = images.get(area, {})
        plan["siteDrawings"] = list(pics.values())[:3]
        for package in plan["packages"]:
            package["files"] = {
                "drawings": [
                    pics[Path(f).stem]
                    for f in package.get("files", {}).get("drawings", [])
                    if Path(f).stem in pics
                ]
            }
        files["data/plans/" + name + "/plan.json"] = encode(plan)
        listing.append(
            {"name": name, "center": plan["center"], "title": plan["meta"]["name"]}
        )
    files["data/plans/index.json"] = encode(listing)
    return listing, world["meta"]["saved"]
