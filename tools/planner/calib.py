"""Calibration build: a small two-floor plant with one machine of every type, every lane count (1, 2 and 4 inputs),
a riser through a lift floor hole, a dispatch drop, the stair tower and wall kinds. Place it in the game, connect it,
save, then run asbuilt.mjs on the save: the measured offsets correct the model (ports, pivots) before big builds.
Usage: python3 -I calib.py <sf-game-data.json> <outDir> [--designer mk2]
Writes calib-plan.json, calib-spec.json and calib-layout.json (feed calib-layout.json to tile-bp.mjs and cad.py)."""
import json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plan import MACHINES, belt_for  # noqa: E402
import layout  # noqa: E402

# (floor, recipe class, inputs delivered by hand = treated as intake streams)
CALIB = [
    (0, "Recipe_IngotIron_C", []),            # Smelter, 1 input (Iron Ore, raw)
    (0, "Recipe_IronPlate_C", []),            # Constructor, 1 input (Iron Ingot from the smelter: internal stream)
    (0, "Recipe_IngotSteel_C", []),           # Foundry, 2 inputs (Iron Ore, Coal)
    (1, "Recipe_IronPlateReinforced_C", ["Desc_IronScrew_C"]),   # Assembler, 2 inputs (plates rise from L1, screws by hand)
    (1, "Recipe_ModularFrameHeavy_C", ["Desc_ModularFrame_C", "Desc_SteelPipe_C", "Desc_SteelPlateReinforced_C", "Desc_IronScrew_C"]),  # Manufacturer, 4 inputs
]


def main(argv):
    gd = json.load(open(argv[1]))["gameData"]
    out = argv[2]; os.makedirs(out, exist_ok=True)
    designer = argv[argv.index("--designer") + 1] if "--designer" in argv else "mk2"
    items, recipes, buildings = gd["items"], gd["recipes"], gd["buildings"]
    raw = {k for k, v in items.items() if v.get("isResource")} | set(gd.get("resources", {}))
    name = lambda k: (items.get(k) or gd.get("resources", {}).get(k) or {}).get("displayName", k)
    steps, made = [], set()
    for fl, rc, by_hand in CALIB:
        r = recipes[rc]
        mcls = next(c for c in r["producedInClasses"] if c in MACHINES)
        short, tag, w, l, h, pfb, size = MACHINES[mcls]
        item = r["products"][0]["itemClassName"]
        steps.append({"item": name(item), "itemClass": item, "recipe": r["displayName"], "recipeClass": rc, "alternate": False, "machine": short, "machineClass": mcls,
                      "tag": tag, "footprint": [w, l, h], "level": fl + 1 + len(steps), "machinesExact": 1.0, "machines": 1, "clock": 1.0,
                      "ratePerMin": r["products"][0]["perMinute"], "powerMW": buildings.get(mcls, {}).get("powerConsumption") or pfb,
                      "inputs": [{"item": name(g["itemClassName"]), "itemClass": g["itemClassName"], "raw": g["itemClassName"] in raw or g["itemClassName"] in by_hand
                                  or g["itemClassName"] not in made and g["itemClassName"] not in {recipes[c][ "products"][0]["itemClassName"] for _, c, _ in CALIB},
                                  "perMin": g["perMinute"], "belt": belt_for(g["perMinute"])} for g in r["ingredients"]],
                      "outBelt": belt_for(r["products"][0]["perMinute"]), "floorHint": fl})
        made.add(item)
    plan = {"target": steps[-1]["item"], "ratePerMin": steps[-1]["ratePerMin"], "calibration": True, "steps": steps,
            "raw": [{"item": i["item"], "perMin": i["perMin"], "minersMk2Normal": 1} for s in steps for i in s["inputs"] if i["raw"]],
            "surplus": [{"item": s["item"], "perMin": s["ratePerMin"]} for s in steps[:-1]],
            "totals": {"machines": len(steps), "powerMW": sum(s["powerMW"] for s in steps)}}
    spec = {"name": "Calibration build", "rationale": "one machine of each type, 1/2/4-input lanes, riser, dispatch, stair",
            "project": "CALIB", "rev": "A", "lengthBays": 8, "coreBays": 1, "aisleM": 2, "machineGapM": 2, "archetype": "hall",
            "floors": [{"name": "Calibration L1", "steps": [s["item"] for s in steps if s["floorHint"] == 0]},
                       {"name": "Calibration L2", "steps": [s["item"] for s in steps if s["floorHint"] == 1]}]}
    json.dump(plan, open(os.path.join(out, "calib-plan.json"), "w"), indent=1)
    json.dump(spec, open(os.path.join(out, "calib-spec.json"), "w"), indent=1)
    lay = layout.build(plan, json.loads(json.dumps(spec)), designer)
    json.dump(lay, open(os.path.join(out, "calib-layout.json"), "w"), indent=1)
    st = lay["stats"]
    print(json.dumps({"building": st["building"], "tiles": st["tiles"], "walkable": st["walkable"], "elements": st["elements"], "issues": lay["issues"]}))


if __name__ == "__main__":
    main(sys.argv)
