"""Compare base runs: tiles and distinct blueprint designs per site, raw-resource units, concrete and the optional ground fill
of each production plant (buildcost.py). Usage (from anywhere):
  python3 -I tools/planner/studies/compare.py <viewer-run-dir> <base-run-dir> [<base-run-dir> ...]
The viewer run gives the terrain for the ground slope; SF_GAME_DATA overrides the game data path."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
PLANNER = os.path.dirname(HERE)
sys.path.insert(0, PLANNER)
import layout, buildcost, base   # noqa: E402

GD = os.environ.get("SF_GAME_DATA") or os.path.join(PLANNER, "..", "..", "references", "ficsit-foreman", "packages", "sf-game-data", "data", "stable", "sf-game-data.json")
if len(sys.argv) < 3:
    sys.exit(__doc__)
gd = json.load(open(GD))["gameData"]; raw = buildcost.raw_weights(gd)
ter = sys.argv[1]
for run in sys.argv[2:]:
    mp = json.load(open(os.path.join(run, "masterplan.json")))
    designs, tiles, tot = set(), 0, {"units": 0, "concrete": 0, "fill": 0}
    print(f"== {run}")
    for s in mp["sites"]:
        d = os.path.join(run, "production" if s["kind"] == "production" else "facilities", s["id"], "layout.json")
        if not os.path.exists(d):
            continue
        L = json.load(open(d)); ks = [t.get("design") or layout.design_key(t) for t in L["tiles"]]
        designs |= set(ks); tiles += len(ks)
        if s["kind"] != "production":
            continue
        g = base.ground_slope(ter, s["x"], s["y"])
        sm = buildcost.summary(L, gd, g, raw)
        b = L["building"]
        tot["units"] += sm["rawUnitsTotal"]; tot["concrete"] += sm["items"].get("Concrete", 0); tot["fill"] += sm["fillFoundations"]
        print(f"  {s['id']}: {len(L['floors'])}F {b['length']:g}x{b['width']:g}x{b['height']:g} | tiles {len(ks)} distinct {len(set(ks))} | raw units {sm['rawUnitsTotal']:.0f} | concrete {sm['items'].get('Concrete', 0)} (fill {sm['fillFoundations']} fdn) | belts {sm['beltM']} m lifts {sm['liftM']} m")
    print(f"  base: {tiles} tiles, {len(designs)} distinct designs | plants: raw units {tot['units']:.0f}, concrete {tot['concrete']}, fill {tot['fill']} foundations")
