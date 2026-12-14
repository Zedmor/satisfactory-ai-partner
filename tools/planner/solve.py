"""Production solver: mixed-integer program over recipes, solved with HiGHS (MIT) through scipy.optimize.milp.
Usage: python3 -I solve.py <sf-game-data.json> "<item>" <rate/min or max> <plan.json> [--alternates none|all|<file.json>] [--limits "Iron Ore=480,Coal=240"]
       [--budget "Reinforced Iron Plate=200,Modular Frame=50"] [--max-machines 30] [--max-power 600] [--rate-step 0.25] [--open-raw]
       [--buy "Steel Pipe,Encased Industrial Beam"]   sub-factory: these come from the hub (made by another factory), not made here
       [--external "Copper Ingot,..."]   inputs filled at the input dock from outside the base (like --buy, labelled external)
       [--also "Aluminum Casing=60,..."]   extra delivered products besides the target
       [--byproducts "Silica=reuse,Petroleum Coke=dock,Polymer Resin=sink"]   by-product outlets (below)
       [--hall]   only what a hall can take (layout.py): solid recipes in machines with hall port data (the old scope)
       [--transmute]   allow the Converter recipes that turn one raw resource into another (off by default: the master plan
                       mines the region's nodes instead; at scarcity weights the solver would otherwise trade power for ore)
       [--tier 0-9] [--mam all|none|"Caterium Ingots,..."]   only recipes and machines unlocked at that tier (techlevel.py)
       [--unlocks unlocks.json]   only what the save has bought (save-info.mjs --unlocks; tier, MAM and alternates from the save)
  rate "max": the highest rate within the raw limits (your nodes), the build budget (machine build costs against what you have)
  and the machine cap, rounded down to --rate-step.
       [--power-weight 0.02] [--machine-weight 0.05] [--module-size n]
Writes a plan (schema 2) that keeps the plan.py step format, so layout.py, verify.py and the rest of the pipeline read it.

Scope: every production building in plan.MACHINES that the basis unlocks (Smelter, Constructor, Assembler, Foundry,
Manufacturer, Refinery, Packager, Blender, Particle Accelerator, Converter, Quantum Encoder) and all their recipes in the
basis: standard, alternates when unlocked, multi-product recipes; solids, liquids and gases.

Model:
  x_r >= 0   machines of recipe r at 100 % (continuous);  y_r integer >= x_r   built machines;  z_r binary   recipe used
  u_i >= 0   supply at the plant edge: raw resources (nodes, extractors, wells; bounded by --limits, water never), bought
             items (--buy, from the hub) and external inputs (--external, filled at the input dock from outside the base)
  o_i >= 0   outlet of item i: the output dock, the AWESOME sink or a store (by-product policy below)
  balance    for every item an equality: sum_r (out_ri - in_ri) x_r + u_i - o_i = demand_i (target and --also rates)
  one recipe per item (as players build it): sum of z_r over the recipes whose main product is i <= 1;  x_r <= M z_r
By-products: every by-product needs an outlet (--byproducts "Item=policy"):
  reuse, none   consumed inside the plant (no outlet): the solver picks the recipes that use it
  dock          exported through the output dock (to the hub or another site)
  sink          the AWESOME sink (sinkable solids only: not fluids, not radioactive)
  store         a store (radioactive waste)
  Defaults: solids dock, liquids and gases reuse, Uranium and Plutonium Waste store. A default outlet applies only to an
  item that is a by-product of a recipe in the basis or made only from such items (Petroleum Coke from Heavy Oil Residue);
  a named policy applies to any item. So the solver never mines and builds just to export.
  When the plan is infeasible it is solved again with every balance relaxed (left-over items at a high price); the error
  names each left-over item, its rate and the recipes in the basis that could consume it.
Stage 1 minimises the weighted raw draw (scarcity weights; water tiny but > 0) plus small power and machine terms.
Stage 2 holds the stage 1 raw cost (within 1 %) and minimises the built machines (sum of y_r), so clocks end up close to 100 %.
--module-size n rounds each step with more than one machine up to whole modules of n machines (lower clocks to match), so
rows become standard, reusable modules: calibrate one module in the game, reuse it everywhere.
Power: fixed-power machines draw the building's power x clock^1.321928; variable-power machines (Particle Accelerator,
Converter, Quantum Encoder) the recipe's (min+max)/2 on average and its max at the peak (powerMaxMW), with the same exponent.

Plan schema 2 ("schema": 2). Every step keeps item/itemClass = the main product, ratePerMin, inputs[].raw/perMin/belt, and adds
  products[] {item, itemClass, perMin, fluid, belt|pipe, to}   (the main product first), byproducts[] (the others, with to),
  inputs[].fluid, inputs[].pipe (fluids, from the basis' pipe tiers) and inputs[].sources [{from, kind, perMin}]: by-products
  first, then the producing step, then RAW, BUY or EXTERNAL; to [{to, kind, perMin}]: a step (kind step), deliver, dock,
  sink or store; powerMW (average) and powerMaxMW (peak).
  Plan level: products[] (target and --also), exports[] (outlets), external[], raw[] {item, perMin, kind ore|water|oil|gas|buy,
  extractors} (net draw from the machine rates; bought items as kind buy, as before), totals.powerMW and totals.powerMaxMW.
"""
import json, math, os, sys
from collections import defaultdict
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)   # our own plan.py (machine table) and techlevel.py
from plan import MACHINES, ESTIMATED, belt_for, pipe_for, MINER_MK2_NORMAL  # noqa: E402

# World extraction maxima (items or m3/min, Satisfactory 1.0, approximate) used as scarcity weights: weight = iron max / resource
# max. Crude oil counts nodes and wells; nitrogen is wells only. Water is unlimited: a tiny weight, so it is still saved on ties.
WORLD_MAX = {"Desc_OreIron_C": 92100, "Desc_OreCopper_C": 36900, "Desc_Stone_C": 69900, "Desc_Coal_C": 42300, "Desc_OreGold_C": 15000,
             "Desc_RawQuartz_C": 13500, "Desc_Sulfur_C": 10800, "Desc_OreBauxite_C": 12300, "Desc_OreUranium_C": 2100, "Desc_SAM_C": 10200,
             "Desc_LiquidOil_C": 22500, "Desc_NitrogenGas_C": 12000}
WATER = "Desc_Water_C"
WATER_WEIGHT = 1e-3
RADIOACTIVE_WASTE = {"Desc_NuclearWaste_C", "Desc_PlutoniumWaste_C"}
POLICIES = ("reuse", "none", "dock", "sink", "store")
RAW_KIND = {"Desc_Water_C": "water", "Desc_LiquidOil_C": "oil", "Desc_NitrogenGas_C": "gas"}
EXTRACTOR_RATE = {"ore": MINER_MK2_NORMAL, "water": 120, "oil": 120, "gas": 60}   # Mk2 miner, water extractor, oil extractor, well satellite (normal)
SURPLUS_PRICE = 1000.0     # diagnostics: price of a left-over unit when every balance is relaxed
EXPORT_PRICE = 1e-4        # a tiny price on outlets: nothing is exported for nothing
POWER_EXP = 1.321928
HALL = {"Build_SmelterMk1_C", "Build_ConstructorMk1_C", "Build_AssemblerMk1_C", "Build_FoundryMk1_C", "Build_ManufacturerMk1_C"}


def opt(argv, k, d):
    return argv[argv.index(k) + 1] if k in argv else d


def fail(msg, **extra):
    print(json.dumps({"error": msg, **extra})); sys.exit(1)


def main(argv):
    gd = json.load(open(argv[1]))["gameData"]
    target_name, rate_arg, out = argv[2], argv[3], argv[4]
    maximize = rate_arg == "max"          # "max": the highest rate the raw limits (--limits) and budgets allow
    rate = 0.0 if maximize else float(rate_arg)
    alt = opt(argv, "--alternates", "none")
    pw, mw = float(opt(argv, "--power-weight", "0.02")), float(opt(argv, "--machine-weight", "0.05"))
    items, recipes, buildings = gd["items"], gd["recipes"], gd["buildings"]
    every = {**gd.get("resources", {}), **items}
    name_of = {k: v.get("displayName") or k for k, v in items.items()}
    for k, v in gd.get("resources", {}).items():
        name_of.setdefault(k, v.get("displayName") or k)
    by_name = {v.get("displayName", "").lower(): k for k, v in every.items()}

    def cls(n):
        k = by_name.get(n.strip().lower())
        if k is None:
            fail(f"unknown item '{n.strip()}'")
        return k

    form = lambda i: every.get(i, {}).get("form") or "solid"
    is_fluid = lambda i: form(i) in ("liquid", "gas")
    sinkable = lambda i: not is_fluid(i) and i not in RADIOACTIVE_WASTE and (every.get(i, {}).get("sinkPoints") or 0) > 0
    target = cls(target_name)
    raw = {k for k, v in items.items() if v.get("isResource")} | set(gd.get("resources", {}))
    allowed_alt = set()
    if alt == "all":
        allowed_alt = {k for k, r in recipes.items() if r.get("isAlternate")}
    elif alt not in ("none", ""):
        allowed_alt = set(json.load(open(alt)))
    TL = None
    if "--unlocks" in argv or "--tier" in argv:   # the unlock basis (techlevel.py): the save's purchases, or the tier (+ named MAM research)
        import techlevel
        if "--unlocks" in argv:
            ub = techlevel.load_unlocks(opt(argv, "--unlocks", ""))
            TL = techlevel.unlocked(gd, int(ub.get("tier", 9)), bought=ub)
        else:
            TL = techlevel.unlocked(gd, int(opt(argv, "--tier", "9")), opt(argv, "--mam", "none"), alt)
        # alternates the basis unlocks for real (MAM research such as Turbofuel, hard drives bought in the save)
        allowed_alt |= {k for k in TL["recipes"] if recipes.get(k, {}).get("isAlternate")}

    def machine_of(r):
        """The production building of a recipe: in the planner's machine table and, with a basis, unlocked."""
        for c in r.get("producedInClasses", []):
            if c in MACHINES and (TL is None or c in TL["buildings"]):
                return c
        return None
    R = [r for k, r in recipes.items() if r.get("products") and machine_of(r) and (not r.get("isAlternate") or k in allowed_alt)]
    if TL is not None:   # technology level: only recipes in the basis
        R = [r for r in R if r["className"] in TL["recipes"] or r["className"] in allowed_alt]
    if "--hall" in argv:   # the hall route: solid, belt-only recipes in the machines layout.py has port data for
        R = [r for r in R if machine_of(r) in HALL and not any(is_fluid(q["itemClassName"]) for q in r["products"] + r["ingredients"])]
    if "--transmute" not in argv:   # ore transmutation (Converter: a raw resource from another) only when asked for
        R = [r for r in R if not (r["products"][0]["itemClassName"] in raw and machine_of(r) == "Build_Converter_C")]
    names = lambda k: [n for n in opt(argv, k, "").split(",") if n.strip()]
    buy = {cls(n) for n in names("--buy")}
    external = {cls(n) for n in names("--external")}
    also = {}
    for part in names("--also"):
        n, v = part.rsplit("=", 1)
        if float(v) > 0:
            also[cls(n)] = float(v)
    policy_set = {}
    for part in names("--byproducts"):
        n, v = part.rsplit("=", 1)
        i, v = cls(n), v.strip().lower()
        if v not in POLICIES:
            fail(f"by-product policy '{v}' for {name_of[i]}: use one of {', '.join(POLICIES)}")
        if v == "sink" and not sinkable(i):
            why = "a fluid" if is_fluid(i) else "radioactive" if i in RADIOACTIVE_WASTE else "not accepted by the AWESOME sink"
            fail(f"{name_of[i]} cannot be sunk ({why}): use reuse, dock" + ("" if is_fluid(i) else " or store"))
        if v == "store" and is_fluid(i):
            fail(f"{name_of[i]} is a fluid: use reuse or dock (a fluid buffer at the output dock)")
        policy_set[i] = v

    def policy(i):
        if i in policy_set:
            return policy_set[i]
        return "store" if i in RADIOACTIVE_WASTE else "reuse" if is_fluid(i) else "dock"
    supply = raw | buy | external
    if buy or external:   # sub-factory: these items come from the hub or from outside the base, so they are inputs like raws
        R = [r for r in R if r["products"][0]["itemClassName"] not in buy | external]
    for i in [target] + list(also):
        if any(p["itemClassName"] == i for r in R for p in r["products"]):
            continue
        why = ""
        if TL is not None:
            from techlevel import unlocked
            first = next((t for t in range(10) if any(r.get("className") in unlocked(gd, t, opt(argv, "--mam", "none"), alt)["recipes"]
                          and any(p["itemClassName"] == i for p in r["products"]) for r in recipes.values())), None)
            at = "in the save's unlocks" if TL["basis"] == "save" else f"at tier {opt(argv, '--tier', '9')}"
            why = f": not unlocked {at}" + (f" (first available at tier {first})" if first is not None else " (MAM research or alternates needed)")
        fail(f"no recipe for {name_of[i]}{why}")
    limits = {}
    for part in filter(None, opt(argv, "--limits", "").split(",")):
        n, v = part.split("="); limits[cls(n)] = float(v)

    I = sorted({p["itemClassName"] for r in R for p in r["products"] + r["ingredients"]} | {target} | set(also))
    sup = [i for i in I if i in supply]
    ii = {k: n for n, k in enumerate(I)}
    # items an outlet may take: a named policy, or (default policy) a by-product of a recipe in the basis and what is made
    # only from by-products, so nothing is mined and built just to be exported
    byp = {p["itemClassName"] for r in R for p in r["products"][1:]}   # by-products of some recipe in the basis
    derived = set(byp)
    grew = True
    while grew:
        grew = False
        for r in R:
            ins = [g["itemClassName"] for g in r["ingredients"]]
            if ins and all(g in derived for g in ins):
                new = {p["itemClassName"] for p in r["products"]} - derived
                if new:
                    derived |= new; grew = True
    outs = [i for i in I if policy(i) in ("dock", "sink", "store") and (i in policy_set or i in derived) and i != target and i not in also]
    nR, nU, nO = len(R), len(sup), len(outs)
    # variable vector: [x (nR), y (nR), z (nR), u (nU), o (nO), t (target rate)]
    nv = 3 * nR + nU + nO + 1
    X, Y, Z, U, O, T = 0, nR, 2 * nR, 3 * nR, 3 * nR + nU, 3 * nR + nU + nO
    A = np.zeros((len(I), nv)); demand = np.zeros(len(I))
    for j, r in enumerate(R):
        for p in r["products"]:
            A[ii[p["itemClassName"]], X + j] += p["perMinute"]
        for g in r["ingredients"]:
            A[ii[g["itemClassName"]], X + j] -= g["perMinute"]
    for k, i in enumerate(sup):
        A[ii[i], U + k] = 1.0
    for k, i in enumerate(outs):
        A[ii[i], O + k] = -1.0
    A[ii[target], T] = -1.0                              # production - consumption + supply - outlet - t = 0 for the target
    for i, v in also.items():
        demand[ii[i]] = v
    cons = [LinearConstraint(A, demand, demand)]        # every balance is an equality: fluids and solids alike
    # construction budgets: machines to build (count cap) and their build cost against what you have (e.g. from the save)
    mcls = [machine_of(r) for r in R]
    cap = opt(argv, "--max-machines", "")
    if cap:
        row = np.zeros((1, nv)); row[0, Y:Y + nR] = 1
        cons.append(LinearConstraint(row, -np.inf, float(cap)))
    budget = {}
    for part in filter(None, opt(argv, "--budget", "").split(",")):
        n, v = part.split("="); budget[cls(n)] = float(v)
    for b_item, amount in budget.items():
        row = np.zeros((1, nv))
        for j, c in enumerate(mcls):
            row[0, Y + j] = sum(g["amount"] for g in buildings.get(c, {}).get("buildCost", []) if g["itemClassName"] == b_item)
        cons.append(LinearConstraint(row, -np.inf, amount))
    M = 1000.0
    link = np.zeros((2 * nR, nv))
    for j in range(nR):
        link[j, X + j], link[j, Z + j] = 1, -M           # x <= M z
        link[nR + j, X + j], link[nR + j, Y + j] = 1, -1  # x <= y
    cons.append(LinearConstraint(link, -np.inf, 0))
    main_of = {}
    for j, r in enumerate(R):
        main_of.setdefault(r["products"][0]["itemClassName"], []).append(j)
    rows = [g for g in main_of.values() if len(g) > 1]
    if rows:
        one = np.zeros((len(rows), nv))
        for n, g in enumerate(rows):
            one[n, [Z + j for j in g]] = 1
        cons.append(LinearConstraint(one, 0, 1))
    lb, ub = np.zeros(nv), np.full(nv, np.inf)
    ub[Z:Z + nR] = 1
    for k, i in enumerate(sup):
        if i in limits:
            ub[U + k] = limits[i]
        elif (maximize or limits) and "--open-raw" not in argv and i not in buy and i not in external and i != WATER:
            ub[U + k] = 0.0          # --limits = the nodes you have: unlisted raw resources are not available (water always is)
    integ = np.zeros(nv); integ[Y:Y + nR] = 1; integ[Z:Z + nR] = 1

    def avg_mw(r, c):
        vp = r.get("variablePower")
        if vp:
            return (vp["min"] + vp["max"]) / 2.0
        return buildings.get(c, {}).get("powerConsumption") or MACHINES[c][5]
    power = np.array([avg_mw(r, c) for r, c in zip(R, mcls)], float)
    w = np.array([WATER_WEIGHT if i == WATER else 92100 / WORLD_MAX.get(i, 92100) for i in sup])
    pcap = opt(argv, "--max-power", "")
    if pcap:   # MW at the solved clocks (linear in clock: a slight overestimate for underclocked machines)
        row = np.zeros((1, nv)); row[0, X:X + nR] = power
        cons.append(LinearConstraint(row, -np.inf, float(pcap)))
    max_rate = None
    if maximize:   # stage 0: the highest target rate within the raw limits and budgets
        if not limits and not budget and not cap:
            fail("rate 'max' needs --limits, --budget or --max-machines")
        c0 = np.zeros(nv); c0[T] = -1.0
        s0 = milp(c0, constraints=cons, integrality=integ, bounds=Bounds(lb, ub), options={"time_limit": 60})
        if s0.status != 0:
            fail(s0.message)
        max_rate = float(s0.x[T])
        step = float(opt(argv, "--rate-step", "0.25"))
        rate = math.floor(max_rate / step + 1e-6) * step
        if rate <= 0:
            fail(f"max rate {max_rate:.3f}/min is below one step ({step})")
    lb[T] = ub[T] = rate
    c1 = np.zeros(nv); c1[U:U + nU] = w; c1[X:X + nR] = pw * power + mw; c1[O:O + nO] = EXPORT_PRICE
    s1 = milp(c1, constraints=cons, integrality=integ, bounds=Bounds(lb, ub), options={"time_limit": 60})
    if s1.status != 0:
        diagnose(s1, A, demand, cons, c1, integ, lb, ub, I, R, mcls, nv, X, nR, name_of, is_fluid, sinkable, policy, policy_set, derived, byp)
    raw_cost = float(w @ s1.x[U:U + nU])
    c2 = np.zeros(nv); c2[Y:Y + nR] = 1.0; c2[X:X + nR] = 0.001 * power; c2[O:O + nO] = EXPORT_PRICE
    hold = np.zeros((1, nv)); hold[0, U:U + nU] = w
    s2 = milp(c2, constraints=cons + [LinearConstraint(hold, -np.inf, raw_cost * 1.01 + 1e-6)], integrality=integ, bounds=Bounds(lb, ub), options={"time_limit": 60})
    sol = s2 if s2.status == 0 else s1
    x, y = sol.x[X:X + nR], np.round(sol.x[Y:Y + nR])
    msize = int(opt(argv, "--module-size", "0"))
    if msize > 1:
        y = np.array([math.ceil(v / msize) * msize if v > 1 else v for v in y], float)
    o_val = {outs[k]: float(sol.x[O + k]) for k in range(nO) if sol.x[O + k] > 1e-6}

    used = [j for j in range(nR) if x[j] > 1e-6]
    deliver = {target: rate, **also}
    made, eaten = defaultdict(float), defaultdict(float)
    for j in used:
        for p in R[j]["products"]:
            made[p["itemClassName"]] += p["perMinute"] * x[j]
        for g in R[j]["ingredients"]:
            eaten[g["itemClassName"]] += g["perMinute"] * x[j]
    # net draw at the plant edge, from the machine rates (not the u variables: they may carry stage-2 slack)
    draw = {}
    for i in sup:
        d = eaten[i] - made[i] + deliver.get(i, 0.0) + o_val.get(i, 0.0)
        if d > 1e-6:
            draw[i] = d
    ptiers = [(t["rate"], t["tier"]) for t in TL["pipes"]] if TL and TL.get("pipes") else None

    def flow(i, v, nd=2):
        """An item stream: belt tier for solids, pipe tier (from the basis) for fluids."""
        f = is_fluid(i)
        return {"item": name_of[i], "itemClass": i, "perMin": round(v, nd), "fluid": f, **({"pipe": pipe_for(v, ptiers)} if f else {"belt": belt_for(v)})}
    steps = []
    for j in used:
        r = R[j]
        item = r["products"][0]["itemClassName"]
        mc = mcls[j]
        short, tag, wd, ln, ht, pfb, size = MACHINES[mc]
        n = int(max(1, y[j])); clock = float(x[j] / n)
        rate_main = r["products"][0]["perMinute"] * x[j]
        vp = r.get("variablePower")
        p_avg = avg_mw(r, mc)
        p_max = float(vp["max"]) if vp else p_avg
        prods = [dict(flow(p["itemClassName"], p["perMinute"] * x[j], 3), to=[]) for p in r["products"]]
        ins = []
        for g in r["ingredients"]:
            gi = g["itemClassName"]
            f = flow(gi, g["perMinute"] * float(x[j]))
            ins.append({"item": f["item"], "itemClass": gi, "raw": gi in supply, "perMin": f["perMin"], "belt": f.get("belt"), "fluid": f["fluid"],
                        **({"pipe": f["pipe"]} if f["fluid"] else {}), "sources": []})
        main_fluid = is_fluid(item)
        steps.append({"item": name_of[item], "itemClass": item, "recipe": r["displayName"], "recipeClass": r["className"], "alternate": bool(r.get("isAlternate")),
                      "machine": short, "machineClass": mc, "tag": tag, "footprint": [wd, ln, ht], "level": None,
                      "machinesExact": round(float(x[j]), 3), "machines": n, "clock": round(clock, 4), "ratePerMin": round(rate_main, 3), "stage": None, "depth": None,
                      "modules": None, "perModule": None, "moduleCells": 2 if size == "L" else 1,
                      "powerMW": round(p_avg * n * clock ** POWER_EXP, 1), "powerMaxMW": round(p_max * n * clock ** POWER_EXP, 1),
                      "variablePower": {"min": vp["min"], "max": vp["max"]} if vp else None,
                      **({"footprintNote": ESTIMATED[mc]} if mc in ESTIMATED else {}),
                      "inputs": ins, "outBelt": None if main_fluid else belt_for(rate_main), **({"outPipe": pipe_for(rate_main, ptiers)} if main_fluid else {}),
                      "products": prods, "byproducts": prods[1:], "_j": j})
    # process levels, counted from the plant edge (raw, bought and external = 0); cycle-safe: a by-product that feeds back
    # into its own chain (a loop) is a back edge and counts 0
    main_step = {s["itemClass"]: k for k, s in enumerate(steps)}
    bp_steps = defaultdict(list)
    for k, s in enumerate(steps):
        for p in s["byproducts"]:
            bp_steps[p["itemClass"]].append(k)
    memo = {}

    def step_level(k, stack):
        if k in memo:
            return memo[k]
        if k in stack:
            return 0
        stack.add(k)
        lv = 1 + max([item_level(g["itemClass"], stack) for g in steps[k]["inputs"]] or [0])
        stack.discard(k)
        memo[k] = lv
        return lv

    def item_level(i, stack):
        if i in supply:
            return 0
        if i in main_step:
            return 0 if main_step[i] in stack else step_level(main_step[i], stack)
        ks = [k for k in bp_steps.get(i, []) if k not in stack]
        return min(step_level(k, stack) for k in ks) if ks else 0
    for k, s in enumerate(steps):
        s["level"] = step_level(k, set())
    maxl = max(s["level"] for s in steps)
    for s in steps:
        s["stage"] = s["level"]; s["depth"] = maxl - s["level"]
    steps.sort(key=lambda s: (s["level"], s["item"]))
    # allocation: every input's sources (by-products first, then the producing step, then RAW / BUY / EXTERNAL) and every
    # product's destinations (consumer steps in step order, then deliver, then the outlet)
    S, D = defaultdict(list), defaultdict(list)
    for s in steps:
        for p in s["byproducts"]:
            S[p["itemClass"]].append(["byproduct", s["item"], None, p["to"], p])
    for s in steps:
        p = s["products"][0]
        S[p["itemClass"]].append(["product", s["item"], None, p["to"], p])
    exact = {}   # unrounded amounts
    for s in steps:
        j = s["_j"]
        for p, q in zip(s["products"], R[j]["products"]):
            exact[id(p)] = q["perMinute"] * x[j]
        for g, q in zip(s["inputs"], R[j]["ingredients"]):
            exact[id(g)] = q["perMinute"] * x[j]
    for i in S:
        for e in S[i]:
            e[2] = exact[id(e[4])]
    for i, d in draw.items():
        kind = "external" if i in external else "buy" if i in buy else "raw"
        S[i].append([kind, kind.upper(), d, None, None])
    deliver_src = {i: [] for i in deliver}
    export_src = {i: [] for i in o_val}
    for s in steps:
        for g in s["inputs"]:
            D[g["itemClass"]].append(["step", s["item"], exact[id(g)], g["sources"]])
    for i, v in deliver.items():
        D[i].append(["deliver", "deliver", v, deliver_src[i]])
    for i, v in o_val.items():
        D[i].append([policy(i), policy(i), v, export_src[i]])
    left = {}
    for i in set(S) | set(D):
        Si, Di = [list(e) for e in S[i]], [list(e) for e in D[i]]
        a = b = 0
        while a < len(Si) and b < len(Di):
            q = min(Si[a][2], Di[b][2])
            if q > 1e-6:
                if Si[a][3] is not None:
                    Si[a][3].append({"to": Di[b][1], "kind": Di[b][0], "perMin": q})
                Di[b][3].append({"from": Si[a][1], "kind": Si[a][0], "perMin": q})
            Si[a][2] -= q; Di[b][2] -= q
            if Si[a][2] <= 1e-6:
                a += 1
            if Di[b][2] <= 1e-6:
                b += 1
        rest = sum(e[2] for e in Si[a:] if e[0] in ("byproduct", "product"))
        if rest > 0.01:
            left[i] = rest

    def tidy(lst, key):
        m = {}
        for e in lst:
            k = (e[key], e["kind"])
            m[k] = m.get(k, 0.0) + e["perMin"]
        lst[:] = [{key: k[0], "kind": k[1], "perMin": round(v, 3)} for k, v in m.items() if v > 5e-4]
    for s in steps:
        s.pop("_j")
        for p in s["products"]:
            tidy(p["to"], "to")
        for g in s["inputs"]:
            tidy(g["sources"], "from")
    for v in list(deliver_src.values()) + list(export_src.values()):
        tidy(v, "from")
    raws_out, seen = [], set()
    for s in steps:   # raw draw (net) in first-use order; bought items as kind 'buy' (they are hub needs, as before)
        for g in s["inputs"]:
            i = g["itemClass"]
            if i in draw and i not in external and i not in seen:
                seen.add(i)
                v = draw[i]
                kind = "buy" if i in buy else RAW_KIND.get(i, "ore")
                raws_out.append({"item": name_of[i], "itemClass": i, "perMin": round(v, 2), "kind": kind, "fluid": is_fluid(i),
                                 "extractors": None if kind == "buy" else math.ceil(v / EXTRACTOR_RATE[kind] - 1e-9),
                                 "minersMk2Normal": math.ceil(v / MINER_MK2_NORMAL - 1e-9)})
    ext_out = [{"item": name_of[i], "itemClass": i, "perMin": round(v, 3), "fluid": is_fluid(i)} for i, v in sorted(draw.items(), key=lambda kv: name_of[kv[0]]) if i in external]
    prod_out = [{"item": name_of[i], "itemClass": i, "perMin": round(v, 3), "fluid": is_fluid(i), "from": deliver_src[i]} for i, v in deliver.items()]
    exp_out = [{"item": name_of[i], "itemClass": i, "perMin": round(v, 3), "fluid": is_fluid(i), "to": policy(i), "from": export_src[i]}
               for i, v in sorted(o_val.items(), key=lambda kv: name_of[kv[0]])]
    surplus = [{"item": name_of[i], "perMin": round(v, 3)} for i, v in sorted(left.items(), key=lambda kv: name_of[kv[0]])]
    bp_items = sorted({p["itemClass"] for s in steps for p in s["byproducts"]} | set(o_val), key=lambda i: name_of[i])
    plan = {"schema": 2, "target": name_of[target], "ratePerMin": rate,
            "solver": {"engine": "HiGHS via scipy.optimize.milp", "alternates": alt, "tier": (str(TL["tier"]) if TL and TL["basis"] == "save" else opt(argv, "--tier", None)),
                       "unlocks": TL["basis"] if TL else None, "mam": ("save" if TL and TL["basis"] == "save" else opt(argv, "--mam", "none")),
                       "buy": sorted(name_of[b] for b in buy), "external": sorted(name_of[b] for b in external),
                       "also": {name_of[k]: v for k, v in also.items()}, "byproducts": {name_of[k]: v for k, v in policy_set.items()},
                       "byproductPolicy": {name_of[i]: policy(i) for i in bp_items},
                       "transmute": "--transmute" in argv, "hall": "--hall" in argv, "moduleSize": msize, "limits": {name_of[k]: v for k, v in limits.items()},
                       "stage1": s1.message, "stage2": s2.message,
                       "maximized": None if max_rate is None else {"maxRatePerMin": round(max_rate, 4), "chosenRatePerMin": rate, "step": float(opt(argv, "--rate-step", "0.25")),
                                                                     "limits": {name_of[k]: v for k, v in limits.items()}, "budget": {name_of[k]: v for k, v in budget.items()},
                                                                     "maxMachines": float(cap) if cap else None, "maxPowerMW": float(pcap) if pcap else None,
                                                                     "binding": [name_of[sup[k]] for k in range(nU) if sup[k] in limits and sol.x[U + k] > limits[sup[k]] - 0.5]},
                       "rawCostWeighted": round(raw_cost, 2), "recipesConsidered": nR},
            "steps": steps, "products": prod_out, "exports": exp_out, "external": ext_out, "raw": raws_out, "surplus": surplus,
            "totals": {"machines": sum(s["machines"] for s in steps), "modules": None, "powerMW": round(sum(s["powerMW"] for s in steps), 1),
                       "powerMaxMW": round(sum(s["powerMaxMW"] for s in steps), 1)}}
    json.dump(plan, open(out, "w"), indent=1)
    extra = (" + " + ", ".join(f"{name_of[k]} {v:g}/min" for k, v in also.items())) if also else ""
    print(f"# {plan['target']} @ {rate}/min{extra}: solver plan (alternates: {alt})\n")
    print("| level | item | /min | recipe | machine | count | clock | MW | by-products |")
    print("|---|---|---|---|---|---|---|---|---|")
    for s in steps:
        bps = "; ".join(f"{p['item']} {p['perMin']:g} -> " + ", ".join(f"{t['to']} {t['perMin']:g}" for t in p["to"]) for p in s["byproducts"])
        mwtxt = f"{s['powerMW']}" + (f" (peak {s['powerMaxMW']})" if s["variablePower"] else "")
        print(f"| {s['level']} | {s['item']} | {s['ratePerMin']} | {s['recipe']}{' (alt)' if s['alternate'] else ''} | {s['machine']} | {s['machines']} | {s['clock'] * 100:.1f}% | {mwtxt} | {bps} |")
    print("\n**Raw:** " + ", ".join(f"{r['item']} {r['perMin']}/min" + (" (bought)" if r["kind"] == "buy" else "") for r in raws_out)
          + ("  **External:** " + ", ".join(f"{e['item']} {e['perMin']:g}/min" for e in ext_out) if ext_out else "")
          + ("  **Exports:** " + ", ".join(f"{e['item']} {e['perMin']:g}/min to {e['to']}" for e in exp_out) if exp_out else "")
          + (f"  **Surplus:** {surplus}" if surplus else ""))
    t = plan["totals"]
    print(f"\n**Totals:** {t['machines']} machines, about {t['powerMW']} MW (peak {t['powerMaxMW']} MW), weighted raw cost {raw_cost:.1f}")


def diagnose(s1, A, demand, cons, c1, integ, lb, ub, I, R, mcls, nv, X, nR, name_of, is_fluid, sinkable, policy, policy_set, derived, byp):
    """The plan is infeasible: solve again with every balance relaxed (a left-over by-product costs SURPLUS_PRICE per unit,
    any other item 100 times more, so the root by-product is named rather than what it could be turned into) and name each
    item that is left over, its rate, where it comes from and the recipes in the basis that could consume it."""
    nI = len(I)
    pad = lambda M_: np.hstack([M_, np.zeros((M_.shape[0], nI))])
    bal = np.hstack([A, -np.eye(nI)])                         # ... - s_i = demand_i, s_i >= 0: a left-over
    cons2 = [LinearConstraint(bal, demand, demand)] + [LinearConstraint(pad(np.atleast_2d(c.A)), c.lb, c.ub) for c in cons[1:]]
    c2 = np.concatenate([c1, np.array([SURPLUS_PRICE * (1 if i in byp else 100) for i in I])])
    s = milp(c2, constraints=cons2, integrality=np.concatenate([integ, np.zeros(nI)]),
             bounds=Bounds(np.concatenate([lb, np.zeros(nI)]), np.concatenate([ub, np.full(nI, np.inf)])), options={"time_limit": 60})
    if s.status != 0 or s.x is None:
        fail(f"infeasible: no plan within the unlock basis, the limits and the budgets ({s1.message})")
    x = s.x[X:X + nR]
    noout = []
    for k, i in enumerate(I):
        v = float(s.x[nv + k])
        if v <= 0.01:
            continue
        bp_of = sorted({R[j]["displayName"] for j in range(nR) if x[j] > 1e-6 and any(p["itemClassName"] == i for p in R[j]["products"][1:])})
        made_by = sorted({R[j]["displayName"] for j in range(nR) if x[j] > 1e-6 and R[j]["products"][0]["itemClassName"] == i})
        users = sorted({f"{r['displayName']} ({_short(mcls[j])})" for j, r in enumerate(R)
                        if any(g["itemClassName"] == i for g in r["ingredients"])})
        noout.append({"item": name_of[i], "perMin": round(v, 3), "fluid": is_fluid(i), "byproductOf": bp_of, "madeBy": made_by,
                      "policy": policy(i), "couldConsume": users})
    if not noout:
        fail(f"infeasible ({s1.message}); relaxing the balances leaves nothing over")
    msgs = []
    for e in noout:
        src = f"by-product of {', '.join(e['byproductOf'])}" if e["byproductOf"] else (f"made by {', '.join(e['madeBy'])}" if e["madeBy"] else "an input")
        i = next(k for k in I if name_of[k] == e["item"])
        if e["fluid"]:
            hint = f'give it a consumer, or export it: --byproducts "{e["item"]}=dock" (a fluid buffer at the output dock)'
        else:
            hint = f'--byproducts "{e["item"]}=dock"' + (f' or "{e["item"]}=sink"' if sinkable(i) else "") + ' (or "store")'
        msgs.append(f"{e['item']} has no outlet: {e['perMin']:g}/min left over ({src}; by-product policy '{e['policy']}'"
                    + ("" if i in policy_set or i in derived else ", not a by-product: no default outlet") + "). "
                    + f"Recipes in the basis that could consume it: {', '.join(e['couldConsume']) or 'none'}. Outlet: {hint}")
    fail("infeasible: " + " | ".join(msgs), noOutlet=noout)


def _short(c):
    return MACHINES[c][0] if c in MACHINES else c


if __name__ == "__main__":
    main(sys.argv)
