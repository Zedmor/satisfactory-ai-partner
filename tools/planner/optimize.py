"""Layout optimizer: searches the spec space with the layout engine and returns Pareto-optimal candidates.
Usage: python3 -I optimize.py <plan.json> <candidates.json> [--designer mk3] [--floors 3-5] [--evals 6000] [--seed 1] [--top 6]
       [--ground gx,gy] [--solid-fill] [--library designs.json] [--material-tolerance 0.08] [--raw-at-grade]
       python3 -I optimize.py --solve <sf-game-data.json> "<item>" <rate> <candidates.json> [--alternates none|all|f.json] [--cells 1,2] [--modules 0,4] [--archetypes hall,modular] ...
       [--tier T --mam ...] or [--unlocks unlocks.json]: the unlock basis (techlevel.py) for the solve variants, the highest belt and the designer
With --solve, production plans are computed by solve.py (HiGHS MILP) for every variant: k identical cells (each making rate/k)
crossed with the standard row-module sizes. Metrics for a k-cell variant are totals over the cells. A cell is designed and
calibrated once and placed k times, so distinct modules and tiles are counted per cell.

The search space covers:
- the floor assignment of every process step, with no backflow (a step sits on or above the floors of its inputs);
- the number of floors, the building length, the aisle width and the machine gap.
Objectives, all minimised:
- materials: raw-resource units to build it (buildcost.py: shell, machines, belts, lifts; with --solid-fill also the
  foundations that fill the ground under the slab on a slope --ground gx,gy, which the game itself does not need);
- blueprints: distinct tile designs that are new (not already in --library, a JSON list of design keys from the plants and
  facilities planned before): every new blueprint is one more file to generate, check and keep track of in the game;
- couplings (belt joins made by hand across tile cuts), machines, footprint (ground area), floor imbalance, empty tiles.
Ranking: materials first, within a tolerance: every candidate within --material-tolerance (default 8 %) of the cheapest is
acceptable, and among those the fewest new blueprints win, then hand joins, footprint and the rest (weights W, each relative
to the best acceptable candidate). So the plan pays at most 8 % more materials to save blueprints, joins and space. Raw intake may go to any floor (risers lift it); --raw-at-grade pins the steps with raw inputs to L1.
Method: random restarts plus hill-climbing mutations, keeping a Pareto archive. The finalists also get the walk test.
The LLM planner then chooses among, or adapts, these candidates instead of guessing from scratch.
"""
import json, math, os, random, statistics, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # our own layout.py, next to this file
import layout  # noqa: E402
import buildcost  # noqa: E402

OBJ = ("materials", "blueprints", "couplings", "machines", "footprint", "imbalance", "emptyTiles")
W = {"materials": 1.0, "blueprints": 1.0, "couplings": 0.6, "machines": 0.5, "footprint": 0.3, "imbalance": 0.3, "emptyTiles": 0.2}
HERE = os.path.dirname(os.path.abspath(__file__))


def opt(argv, k, d):
    return argv[argv.index(k) + 1] if k in argv else d


def solve_variants(argv):
    import subprocess
    gd, item, rate, out = argv[2], argv[3], float(argv[4]), argv[5]
    alt = opt(argv, "--alternates", "none")
    vdir = os.path.splitext(out)[0] + "-plans"
    os.makedirs(vdir, exist_ok=True)
    variants = []
    for k in map(int, opt(argv, "--cells", "1,2").split(",")):
        for m in map(int, opt(argv, "--modules", "0,4").split(",")):
            path = os.path.join(vdir, f"plan-k{k}-m{m}.json")
            extra = [x for k_ in ("--limits", "--tier", "--mam", "--unlocks") if k_ in argv for x in (k_, opt(argv, k_, ""))]
            subprocess.run([sys.executable, "-I", os.path.join(HERE, "solve.py"), gd, item, str(rate / k), path, "--alternates", alt, "--module-size", str(m), *extra],
                           check=True, capture_output=True, text=True)
            variants.append({"cells": k, "moduleSize": m, "plan": path, "data": json.load(open(path))})
    return variants, out


def main(argv):
    if "--solve" in argv:
        variants, out_path = solve_variants(argv)
    else:
        variants, out_path = [{"cells": 1, "moduleSize": int(opt(argv, "--module-size", "0")), "plan": argv[1], "data": json.load(open(argv[1]))}], argv[2]
    for v in variants:   # halls take solid, one-product steps with measured ports; anything else is a process block (WP4)
        why = layout.block_route_reason(v["data"])
        if why:
            print(json.dumps({"error": why})); sys.exit(1)
    archetypes = opt(argv, "--archetypes", "hall").split(",")
    tl = None
    if "--tier" in argv or "--unlocks" in argv:   # technology level: designer and belt tier follow what is unlocked
        import techlevel
        gd_ = json.load(open(argv[2] if "--solve" in argv else os.environ.get("SF_GAME_DATA", os.path.join(HERE, "../../references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json"))))["gameData"]
        if "--unlocks" in argv:   # basis 'save': what the save has bought
            ub = techlevel.load_unlocks(opt(argv, "--unlocks", ""))
            tl = techlevel.unlocked(gd_, int(ub.get("tier", 9)), bought=ub)
        else:
            tl = techlevel.unlocked(gd_, int(opt(argv, "--tier", "9")), opt(argv, "--mam", "none"))
        if not tl["designer"] and "--designer" not in argv:
            print(f"tier {tl['tier']}: no Blueprint Designer yet; laying out for Mk1 tile sizes, build by hand from the plans", file=sys.stderr)
    designer = opt(argv, "--designer", (tl["designer"] or "Mk1").lower() if tl else "mk3")
    max_belt = opt(argv, "--max-belt", tl["belt"]["tier"] if tl and tl["belt"] else None)
    signs = techlevel.signs_ok(tl) if tl else True   # label signs only with the Label Sign Bundle (AWESOME shop) in the basis
    fmin, fmax = map(int, opt(argv, "--floors", "3-5").split("-"))
    evals, top = int(opt(argv, "--evals", "6000")), int(opt(argv, "--top", "6"))
    rng = random.Random(int(opt(argv, "--seed", "1")))
    max_tiles = int(opt(argv, "--max-tiles", "0"))   # blueprint placements budget (all cells, incl. stair and roof tiles)
    V = {}
    for v in variants:
        st = sorted(v["data"]["steps"], key=lambda s: (s["level"], s["item"]))
        V[id(v)] = {"steps": st, "items": [s["item"] for s in st], "feeds": {s["item"]: [i["item"] for i in s["inputs"] if not i["raw"]] for s in st},
                    "by_item": {s["item"]: s for s in st}}
        V[id(v)]["users"] = {it: [s["item"] for s in st if it in V[id(v)]["feeds"][s["item"]]] for it in V[id(v)]["items"]}
    cur_v = None
    items = feeds = users = by_item = plan = None
    at_grade = "--raw-at-grade" in argv   # optional design basis: raw intake and hot works on L1 (default: risers lift raw intake to any floor)
    ground = tuple(map(float, opt(argv, "--ground", "0,0").split(",")))
    library = set(json.load(open(opt(argv, "--library", "")))) if "--library" in argv and os.path.exists(opt(argv, "--library", "")) else set()
    gdata = json.load(open(argv[2] if "--solve" in argv else os.environ.get("SF_GAME_DATA", os.path.join(HERE, "../../references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json"))))["gameData"]
    raw = buildcost.raw_weights(gdata)
    solid_fill, tol = "--solid-fill" in argv, float(opt(argv, "--material-tolerance", "0.08"))
    raw_users = set()

    def use_variant(v):
        nonlocal items, feeds, users, by_item, plan, cur_v, raw_users
        d = V[id(v)]
        items, feeds, users, by_item, plan, cur_v = d["items"], d["feeds"], d["users"], d["by_item"], v["data"], v
        raw_users = {s["item"] for s in v["data"]["steps"] if any(i["raw"] for i in s["inputs"])} if at_grade else set()

    def random_assign(K):
        a = {}
        for it in items:   # topological order (levels ascend)
            lb = max([a[p] for p in feeds[it]] + [0])
            a[it] = 0 if it in raw_users else min(K - 1, lb + (0 if rng.random() < 0.55 else rng.randint(0, K - 1 - lb)))
        return a

    def valid(a, K):
        return all(a[it] >= max([a[p] for p in feeds[it]] + [0]) for it in items) and len(set(a.values())) == K and all(a[it] == 0 for it in raw_users)

    def to_spec(a, K, Lb, aisle, gap, arch="hall"):
        floors = []
        for f in range(K):
            st = sorted([it for it in items if a[it] == f], key=lambda it: (by_item[it]["level"], -by_item[it]["machines"]))
            name = " & ".join(st[:2]) + (" +" if len(st) > 2 else "")
            floors.append({"name": name[:32], "steps": st})
        return {"name": f"opt {cur_v['cells']}x {K}F L{Lb} a{aisle} g{gap} {arch}{' m' + str(cur_v['moduleSize']) if cur_v['moduleSize'] else ''}",
                "rationale": "optimizer candidate", "lengthBays": Lb, "coreBays": 1, "aisleM": aisle, "machineGapM": gap, "floors": floors,
                "archetype": arch, "moduleSize": cur_v["moduleSize"], "cells": cur_v["cells"], **({"maxBelt": max_belt} if max_belt else {}),
                **({} if signs else {"signs": False})}

    def evaluate(spec, walk=False):
        lay = layout.build(plan, json.loads(json.dumps(spec)), designer, walk=walk)
        st = lay["stats"]
        b = st["building"]
        per = [f["machines"] for f in st["floors"]]
        bad = [i for i in lay["issues"] if "deeper than" in i or "does not fit" in i or "larger than" in i or "backflow" in i or "extended" in i or i.startswith("bus ") or i.startswith("tier:")]
        k = spec.get("cells", 1)
        parts, _ = buildcost.items(lay, gdata, ground, solid_fill, tl["storage"] if tl else None)
        mat = round(k * sum(v * raw(c) for p in parts.values() for c, v in p.items()))
        designs = {t["design"] for t in lay["tiles"]}
        m = {"materials": mat, "blueprints": len(designs - library), "blueprintsDistinct": len(designs), "footprint": round(k * b["lengthM"] * b["widthM"]),
             "volume": round(k * b["lengthM"] * b["widthM"] * b["heightM"]), "couplings": k * st["tiles"]["couplings"]["belt"],
             "machines": k * sum(per), "modules": st["modules"]["distinct"], "cells": k, "moduleSize": spec.get("moduleSize", 0), "archetype": spec.get("archetype", "hall"),
             "risers": k * st["streams"]["liftSegments"], "imbalance": round(statistics.pstdev(per) / max(1e-9, statistics.mean(per)), 3),
             "emptyTiles": k * sum(1 for t in lay["tiles"] if t["floor"] != "RF" and t["row"] != "ST" and not any(t.get(x) for x in ("machines", "nodes", "lifts", "belts", "risers"))),
             "tilesPerCell": st["tiles"]["count"], "tilesTotal": k * st["tiles"]["count"], "size": [b["lengthM"], b["widthM"], b["heightM"]], "floors": b["floors"],
             "powerMW": round(k * sum(f["powerMW"] for f in st["floors"]), 1), "machinesPerFloor": per, "issues": bad}
        if max_tiles and m["tilesTotal"] > max_tiles:
            m["issues"] = m["issues"] + [f"{m['tilesTotal']} tiles > budget {max_tiles}"]
        if walk:
            m["walkable"] = st["walkable"]
            m["maxWalkM"] = max(f["walk"]["maxWalkM"] or 0 for f in st["floors"])
        return m

    dominates = lambda p, q: all(p[o] <= q[o] for o in OBJ) and any(p[o] < q[o] for o in OBJ)
    archive = []   # (metrics, spec)

    def offer(spec):
        m = evaluate(spec)
        if m["issues"]:
            return m, False
        if any(dominates(a[0], m) or all(a[0][o] == m[o] for o in OBJ) for a in archive):
            return m, False
        archive[:] = [a for a in archive if not dominates(m, a[0])] + [(m, spec)]
        return m, True

    # floor counts each variant can actually fill (bought or raw inputs pin steps to L1, so a small plant may only fit
    # one or two floors); without this the search below would spin forever on impossible counts
    feasible = {}
    for v in variants:
        use_variant(v)
        ks = [K for K in range(fmin, fmax + 1) if K <= len(items) and any(valid(random_assign(K), K) for _ in range(400))]
        if not ks:   # fall back to the fewest floors the plant can fill (1 always works)
            ks = [next(K for K in range(1, len(items) + 1) if any(valid(random_assign(K), K) for _ in range(400)))]
        feasible[id(v)] = ks
    n = 0
    while n < evals:
        v = rng.choice(variants)
        use_variant(v)
        arch = rng.choice(archetypes)
        K = rng.choice(feasible[id(v)])
        a = random_assign(K)
        if not valid(a, K):
            continue
        Lb, aisle, gap = rng.randint(6, 18 if arch == "hall" else 24), rng.choice([0, 2, 4]), rng.choice([0, 2])
        spec = to_spec(a, K, Lb, aisle, gap, arch)
        cur, _ = offer(spec); n += 1
        for _ in range(40):   # hill-climb on a weighted score from this start
            a2, L2, ai2, g2 = dict(a), Lb, aisle, gap
            r = rng.random()
            if r < 0.6:
                it = rng.choice(items); d = rng.choice([-1, 1])
                a2[it] = a2[it] + d
                if not (0 <= a2[it] < K) or any(a2[u] < a2[it] for u in users[it]) or not valid(a2, K):
                    continue
            elif r < 0.85:
                L2 = min(18, max(6, Lb + rng.choice([-1, 1])))
            elif r < 0.95:
                ai2 = rng.choice([0, 2, 4])
            else:
                g2 = rng.choice([0, 2])
            sp2 = to_spec(a2, K, L2, ai2, g2, arch)
            m2, _ = offer(sp2); n += 1
            score = lambda m: m["materials"] / 2e4 + m["blueprints"] / 8 + m["couplings"] / 40 + m["machines"] / 30 + m["footprint"] / 4e4 + 2 * m["imbalance"] + m["emptyTiles"] / 6 + (99 if m["issues"] else 0)
            if score(m2) <= score(cur):
                a, Lb, aisle, gap, cur = a2, L2, ai2, g2, m2
    if not archive:   # nothing passed (e.g. every spec over the tile budget)
        json.dump({"evaluated": n, "pareto": 0, "designer": designer, "objectives": OBJ, "maxTiles": max_tiles,
                   "variants": [{"cells": v["cells"], "moduleSize": v["moduleSize"], "plan": v["plan"], "machines": v["data"]["totals"]["machines"]} for v in variants],
                   "candidates": []}, open(out_path, "w"), indent=1)
        print(f"evaluated {n} specs, none feasible" + (f" within {max_tiles} tiles" if max_tiles else ""))
        return
    # rank the Pareto archive by a normalised weighted score; keep a diverse top list (prefer distinct floor counts)
    mins = {o: max(1e-9, min(a[0][o] for a in archive)) for o in OBJ}
    pad = {"imbalance": 0.05, "blueprints": 1, "emptyTiles": 1}   # objectives that can be 0: compare against best + pad
    ok = [a for a in archive if a[0]["materials"] <= (1 + tol) * mins["materials"]]
    rest = [o for o in OBJ if o != "materials"]
    mins2 = {o: max(1e-9, min(a[0][o] for a in ok)) for o in rest}
    ranked = sorted(ok, key=lambda a: (sum(W[o] * (a[0][o] + pad.get(o, 0)) / (mins2[o] + pad.get(o, 0)) for o in rest), a[0]["materials"])) + \
        sorted([a for a in archive if a not in ok], key=lambda a: a[0]["materials"])
    picks, seen = [], {}
    for m, s in ranked:   # diverse top list: at most two per (cells, module, archetype, floors)
        key = (m["cells"], m["moduleSize"], m["archetype"], m["floors"])
        if seen.get(key, 0) >= 2:
            continue
        seen[key] = seen.get(key, 0) + 1; picks.append((m, s))
        if len(picks) >= top:
            break
    out = []
    for k, (m, s) in enumerate(picks):
        v = next(v for v in variants if v["cells"] == s["cells"] and v["moduleSize"] == s["moduleSize"])
        use_variant(v)
        mw = evaluate(s, walk=True)
        out.append({"rank": k + 1, "metrics": mw, "spec": s, "plan": v["plan"]})
    json.dump({"evaluated": n, "pareto": len(archive), "designer": designer, "objectives": OBJ,
               "variants": [{"cells": v["cells"], "moduleSize": v["moduleSize"], "plan": v["plan"], "machines": v["data"]["totals"]["machines"]} for v in variants],
               "candidates": out}, open(out_path, "w"), indent=1)
    print(f"evaluated {n} specs, Pareto front {len(archive)}, top {len(out)}:")
    for c in out:
        m = c["metrics"]
        print(f" #{c['rank']} {m['cells']} cell(s) x {m['floors']}F {m['archetype']} module {m['moduleSize'] or '-'}: cell {m['size'][0]:.0f}x{m['size'][1]:.0f}x{m['size'][2]:.0f} m | "
              f"materials {m['materials']} new blueprints {m['blueprints']}/{m['blueprintsDistinct']} footprint {m['footprint']} m2 couplings {m['couplings']} machines {m['machines']} {m['powerMW']} MW | tiles/cell {m['tilesPerCell']} "
              f"imb {m['imbalance']} empty tiles {m['emptyTiles']} walk {m['walkable']}")


if __name__ == "__main__":
    main(sys.argv)
