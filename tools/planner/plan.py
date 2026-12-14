"""First-level requirements planner (prototype of the MRP run).
Usage: python3 -I plan.py <sf-game-data.json> "<item display name>" <rate_per_min> [out.json]
Expands the full production chain using standard (non-alternate) machine recipes. Reports, per step: recipe,
machine count and clock speed, power, modules (machine rows that fit the module standard), and belt tiers for each flow.
Also reports the raw resources needed."""
import json, math, sys
from collections import defaultdict

# class: (short name, tag, width_m (X at yaw 0), length_m (Y; inputs at -Y, outputs at +Y), height_m, power_MW fallback, size class)
# Footprints are approximate (wiki values, rounded). Port sides were checked against community blueprints (tools/bp-lab).
MACHINES = {
    "Build_SmelterMk1_C": ("Smelter", "SM", 6, 9, 9, 4, "S"),
    "Build_ConstructorMk1_C": ("Constructor", "CN", 8, 10, 8, 4, "S"),
    "Build_AssemblerMk1_C": ("Assembler", "AS", 10, 15, 11, 15, "M"),
    "Build_FoundryMk1_C": ("Foundry", "FY", 10, 9, 9, 16, "M"),
    "Build_ManufacturerMk1_C": ("Manufacturer", "MN", 18, 20, 12, 55, "L"),
    "Build_OilRefinery_C": ("Refinery", "RF", 10, 20, 31, 30, "L"),
    "Build_Packager_C": ("Packager", "PK", 8, 8, 11, 10, "S"),
    "Build_Blender_C": ("Blender", "BL", 18, 16, 15, 75, "L"),
    # variable-power machines: power fallback = the average of the usual recipe cycle (the solver uses each recipe's own)
    "Build_HadronCollider_C": ("Particle Accelerator", "PA", 24, 38, 32, 1000, "L"),
    "Build_Converter_C": ("Converter", "CV", 16, 16, 17, 250, "L"),
    "Build_QuantumEncoder_C": ("Quantum Encoder", "QE", 22, 48, 18, 1000, "L"),
}
# Footprints that are estimates (wiki dimensions, not measured from templates or a save): the solver can name these
# machines, but no layout should rely on them until buildings.json has measured data (docs/07 calibration).
ESTIMATED = {
    "Build_OilRefinery_C": "wiki dimensions (approximate)",
    "Build_Packager_C": "wiki dimensions (approximate)",
    "Build_Blender_C": "wiki dimensions (approximate)",
    "Build_HadronCollider_C": "wiki dimensions (estimate, not measured)",
    "Build_Converter_C": "wiki dimensions (estimate, not measured)",
    "Build_QuantumEncoder_C": "wiki dimensions (estimate, not measured)",
}
MODULE_WIDTH_M = 32          # one module = one row of machines inside a 32 m cell (L-class machines get 2 cells)
BELTS = [(60, "Mk1"), (120, "Mk2"), (270, "Mk3"), (480, "Mk4"), (780, "Mk5"), (1200, "Mk6")]
PIPES = [(300, "Mk1"), (600, "Mk2")]   # m3/min
MINER_MK2_NORMAL = 120       # ore/min from a Mk2 miner on a normal node at 100 %

def belt_for(rate):
    for cap, name in BELTS:
        if rate <= cap + 1e-9:
            return name
    return f"{math.ceil(rate / 1200)}x Mk6"

def pipe_for(rate, tiers=None):
    """Pipe tier for a fluid flow in m3/min: the lowest tier that carries it (tiers: [(capacity, name)], cheapest first,
    e.g. the unlock basis' pipes; default Mk1 300 and Mk2 600); parallel top-tier pipes above the top tier."""
    tiers = tiers or PIPES
    for cap, name in tiers:
        if rate <= cap + 1e-9:
            return name
    cap, name = tiers[-1]
    return f"{math.ceil(rate / cap - 1e-9)}x {name}"

def main(src, target_name, rate, out=None):
    gd = json.load(open(src))["gameData"]
    items, recipes, buildings = gd["items"], gd["recipes"], gd["buildings"]
    name_of = {k: v.get("displayName") or k for k, v in items.items()}
    for k, v in gd.get("resources", {}).items():
        name_of.setdefault(k, (v.get("displayName") if isinstance(v, dict) else None) or k.replace("Desc_", "").replace("_C", ""))
    by_name = {v.get("displayName", "").lower(): k for k, v in items.items()}
    target = by_name[target_name.lower()]
    raw = {k for k, v in items.items() if v.get("isResource")} | set(gd.get("resources", {}).keys())

    def recipe_for(item):
        cands = [r for r in recipes.values()
                 if not r.get("isAlternate") and any(p["itemClassName"] == item for p in r["products"])
                 and any(c in MACHINES for c in r.get("producedInClasses", []))]
        # Prefer the recipe whose main (first) product is this item.
        cands.sort(key=lambda r: (r["products"][0]["itemClassName"] != item, len(r["ingredients"])))
        return cands[0] if cands else None

    demand = defaultdict(float)   # item -> per minute
    order, depth = [], {}
    def visit(item, qty, d):
        demand[item] += qty
        depth[item] = max(depth.get(item, 0), d)
        if item in raw:
            return
        r = recipe_for(item)
        if r is None:
            raw.add(item); return
        out_rate = next(p["perMinute"] for p in r["products"] if p["itemClassName"] == item)
        n = qty / out_rate
        for ing in r["ingredients"]:
            visit(ing["itemClassName"], ing["perMinute"] * n, d + 1)
        if item not in order:
            order.append(item)
    visit(target, rate, 0)

    lvl = {}
    def level(item):  # process level counted from the raw resources (raw = 0)
        if item in raw:
            return 0
        if item not in lvl:
            lvl[item] = 1 + max(level(i["itemClassName"]) for i in recipe_for(item)["ingredients"])
        return lvl[item]

    steps = []
    for item in order:
        r = recipe_for(item)
        mcls = next(c for c in r["producedInClasses"] if c in MACHINES)
        short, tag, w, l, h, p_fallback, size = MACHINES[mcls]
        out_rate = next(p["perMinute"] for p in r["products"] if p["itemClassName"] == item)
        exact = demand[item] / out_rate
        n = math.ceil(exact - 1e-9)
        clock = exact / n
        cells = 2 if size == "L" else 1
        per_module = max(1, (MODULE_WIDTH_M * cells) // w)
        modules = math.ceil(n / per_module)
        power = (buildings.get(mcls, {}).get("powerConsumption") or p_fallback) * n * (clock ** 1.321928)
        steps.append({
            "item": name_of[item], "itemClass": item, "recipe": r["displayName"], "recipeClass": r["className"],
            "machine": short, "machineClass": mcls, "tag": tag, "footprint": [w, l, h], "level": level(item), "machinesExact": round(exact, 3), "machines": n, "clock": round(clock, 4),
            "ratePerMin": round(demand[item], 3), "stage": None, "depth": depth[item],
            "modules": modules, "perModule": per_module, "moduleCells": cells, "powerMW": round(power, 1),
            "inputs": [{"item": name_of.get(i["itemClassName"], i["itemClassName"]), "itemClass": i["itemClassName"], "raw": i["itemClassName"] in raw, "perMin": round(i["perMinute"] * exact, 2), "belt": belt_for(i["perMinute"] * exact)} for i in r["ingredients"]],
            "outBelt": belt_for(demand[item]),
        })
    maxd = max(s["depth"] for s in steps)
    for s in steps:
        s["stage"] = maxd - s["depth"] + 1  # 1 = closest to the raw resources
    steps.sort(key=lambda s: (s["stage"], s["item"]))
    raws = [{"item": name_of.get(i, i), "perMin": round(demand[i], 2), "minersMk2Normal": math.ceil(demand[i] / MINER_MK2_NORMAL)}
            for i in demand if i in raw]
    plan = {"target": name_of[target], "ratePerMin": rate, "steps": steps, "raw": raws,
            "totals": {"machines": sum(s["machines"] for s in steps), "modules": sum(s["modules"] for s in steps),
                       "powerMW": round(sum(s["powerMW"] for s in steps), 1)}}
    if out:
        json.dump(plan, open(out, "w"), indent=1)
    print(f"# {plan['target']} @ {rate}/min: first-level requirements\n")
    print("| stage | item | /min | recipe | machine | count | clock | modules | power MW | inputs |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for s in steps:
        ins = "; ".join(f"{i['item']} {i['perMin']}/min ({i['belt']})" for i in s["inputs"])
        print(f"| {s['stage']} | {s['item']} | {s['ratePerMin']} | {s['recipe']} | {s['machine']} | {s['machines']} | {s['clock']*100:.0f}% | {s['modules']}×{s['perModule']} | {s['powerMW']} | {ins} |")
    print("\n**Raw resources:** " + ", ".join(f"{r['item']} {r['perMin']}/min (~{r['minersMk2Normal']} Mk2 miners, normal node)" for r in raws))
    t = plan["totals"]
    print(f"\n**Totals:** {t['machines']} machines in {t['modules']} modules, about {t['powerMW']} MW (production only, excluding miners)")

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], float(sys.argv[3]), sys.argv[4] if len(sys.argv) > 4 else None)
