"""Capacity search: the most of an item you can make from your nodes, within a blueprint-tile budget.
Usage: python3 -I capacity.py <sf-game-data.json> "<item>" <out.json> --limits "Iron Ore=480,Coal=240,..." [--max-tiles 40]
       [--alternates none|all|<file.json>] [--designer mk1|mk2|mk3] [--floors 1-3] [--cells 1] [--modules 0] [--archetypes hall]
       [--evals 1500] [--rate-step 0.25] [--max-power MW] [--max-machines n] [--budget "Modular Frame=40,..."]
       [--tier 0-9] [--mam ...]   technology level: recipes, machines, designer and belt tiers that are unlocked
1. solve.py at rate "max": the highest rate the raw limits (your nodes), power, machine cap and build budget allow.
2. Bisection on the rate (multiples of --rate-step): the highest rate for which optimize.py finds a spec that passes the
   engine checks and fits in --max-tiles placements (all cells, stair and roof tiles included).
Writes out.json (both rates, the chosen spec, plan and metrics, the search log) plus <out>-plan.json and <out>-spec.json."""
import json, math, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def opt(argv, k, d):
    return argv[argv.index(k) + 1] if k in argv else d


def passthrough(argv, keys):
    return [x for k in keys if k in argv for x in (k, opt(argv, k, ""))]


def main(argv):
    gd, item, out = argv[1], argv[2], argv[3]
    base = os.path.splitext(out)[0]
    work = base + "-work"; os.makedirs(work, exist_ok=True)
    step = float(opt(argv, "--rate-step", "0.25"))
    solver_opts = passthrough(argv, ["--alternates", "--limits", "--max-power", "--max-machines", "--budget", "--rate-step", "--tier", "--mam"])
    r = subprocess.run([PY, "-I", os.path.join(HERE, "solve.py"), gd, item, "max", os.path.join(work, "plan-max.json"), *solver_opts], capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stdout[-800:], r.stderr[-800:]); sys.exit(1)
    pmax = json.load(open(os.path.join(work, "plan-max.json")))
    r0 = pmax["solver"]["maximized"]["chosenRatePerMin"]
    log = [{"step": "raw/budget limit", "rate": r0, "maxRate": pmax["solver"]["maximized"]["maxRatePerMin"], "binding": pmax["solver"]["maximized"]["binding"],
            "machines": pmax["totals"]["machines"], "powerMW": pmax["totals"]["powerMW"]}]
    print(f"raw/budget-limited: {r0}/min ({pmax['totals']['machines']} machines, {pmax['totals']['powerMW']} MW; binding {pmax['solver']['maximized']['binding']})")
    max_tiles = int(opt(argv, "--max-tiles", "0"))
    opt_opts = passthrough(argv, ["--alternates", "--limits", "--designer", "--floors", "--cells", "--modules", "--archetypes", "--evals", "--max-tiles", "--tier", "--mam", "--max-belt"])
    opt_opts += [] if "--cells" in argv else ["--cells", "1"]
    opt_opts += [] if "--modules" in argv else ["--modules", "0"]
    opt_opts += [] if "--evals" in argv else ["--evals", "1500"]

    def feasible(rate):
        path = os.path.join(work, f"cand-{rate:g}.json")
        rr = subprocess.run([PY, "-I", os.path.join(HERE, "optimize.py"), "--solve", gd, item, str(rate), path, *opt_opts], capture_output=True, text=True)
        if rr.returncode != 0:
            log.append({"rate": rate, "error": (rr.stderr or rr.stdout)[-300:]}); return None
        c = json.load(open(path))
        ok = [x for x in c["candidates"] if x["metrics"].get("walkable", True)]
        best = min(ok, key=lambda x: (x["metrics"]["tilesTotal"], x["metrics"]["volume"])) if ok else None
        log.append({"rate": rate, "feasible": bool(best), "evaluated": c["evaluated"], "pareto": c["pareto"],
                    "tiles": best["metrics"]["tilesTotal"] if best else None, "size": best["metrics"]["size"] if best else None})
        print(f"  {rate:g}/min: " + (f"fits, {best['metrics']['tilesTotal']} tiles, {best['metrics']['floors']} floors, {best['metrics']['size']}" if best else "no spec within the tile budget"))
        return best

    chosen, rate_ok = None, None
    if not max_tiles:
        chosen, rate_ok = feasible(r0), r0
    else:
        lo, hi = 0, int(round(r0 / step))          # in steps: lo feasible (0 = nothing), hi = upper bound
        best_hi = feasible(hi * step)
        if best_hi:
            chosen, rate_ok = best_hi, hi * step
        else:
            while hi - lo > 1:
                mid = (lo + hi) // 2
                b = feasible(mid * step)
                if b:
                    lo, chosen, rate_ok = mid, b, mid * step
                else:
                    hi = mid
    res = {"item": item, "rawLimitedRatePerMin": r0, "tileBudget": max_tiles or None, "ratePerMin": rate_ok if chosen else None,
           "limitedBy": ("raw/budget" if rate_ok == r0 else "tiles") if chosen else "nothing fits", "log": log}
    if chosen:
        res.update({"metrics": chosen["metrics"], "spec": chosen["spec"], "plan": chosen["plan"]})
        json.dump(chosen["spec"], open(base + "-spec.json", "w"), indent=1)
        json.dump(json.load(open(chosen["plan"])), open(base + "-plan.json", "w"), indent=1)
    json.dump(res, open(out, "w"), indent=1)
    print(json.dumps({k: res[k] for k in ("rawLimitedRatePerMin", "tileBudget", "ratePerMin", "limitedBy")}))


if __name__ == "__main__":
    main(sys.argv)
