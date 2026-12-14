"""Solver matrix (WP2 of the planner upgrade): 16 plans at tier 9 with every MAM research, over every production machine.
Usage: python3 -I studies/solver-matrix.py <sf-game-data.json> <outdir>
Each case runs solve.py into <outdir>/<case>.json and must exit 0, pass verify.py --plan (G1) and leave no fluid in surplus
(nothing left over, no fluid exported: fluids default to reuse). Case checks:
  - Plastic 60 exports Petroleum Coke (made from its Heavy Oil Residue) to the dock;
  - Superposition Oscillator 5 reuses the Quantum Encoder's Dark Matter Residue in the Dark Matter Crystal step;
  - every Particle Accelerator, Converter and Quantum Encoder step has powerMW = machines x (min+max)/2 x clock^1.321928
    and powerMaxMW = machines x max x clock^1.321928, with min and max from the recipe in the game data.
Prints one line per case and 'matrix: n/16 ok' (exit 1 unless all pass).
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLANNER = os.path.dirname(HERE)
sys.path.insert(0, PLANNER)
import verify  # noqa: E402

CASES = [
    ("Plastic", 60, []), ("Rubber", 60, []), ("Plastic", 60, ["--alternates", "all"]), ("Battery", 20, []),
    ("Fused Modular Frame", 1.5, []), ("Nuclear Pasta", 0.25, ["--external", "Pressure Conversion Cube"]), ("Turbofuel", 30, []),
    ("Rocket Fuel", 20, []), ("Ionized Fuel", 40, ["--external", "Power Shard"]), ("Uranium Fuel Rod", 0.2, []),
    ("Encased Uranium Cell", 10, []), ("Superposition Oscillator", 5, ["--external", "Crystal Oscillator,Alclad Aluminum Sheet"]),
    ("Nitric Acid", 30, []), ("Packaged Fuel", 40, []), ("Diamonds", 30, []), ("Time Crystal", 6, []),
]
VARIABLE = {"Build_HadronCollider_C", "Build_Converter_C", "Build_QuantumEncoder_C"}


def case_checks(item, extra, plan, recipes):
    bad = []
    if item == "Plastic" and not extra:
        if not any(e["item"] == "Petroleum Coke" and e["to"] == "dock" for e in plan["exports"]):
            bad.append(f"Petroleum Coke is not exported to the dock (exports: {[(e['item'], e['to']) for e in plan['exports']]})")
    if item == "Superposition Oscillator":
        qe = next((s for s in plan["steps"] if s["machineClass"] == "Build_QuantumEncoder_C"), None)
        dmc = {s["item"] for s in plan["steps"] if s["recipe"] == "Dark Matter Crystal"}
        bp = next((b for b in (qe or {}).get("byproducts", []) if b["item"] == "Dark Matter Residue"), None)
        if not bp or not any(t["kind"] == "step" and t["to"] in dmc for t in bp["to"]):
            bad.append(f"the Quantum Encoder's Dark Matter Residue does not go to the Dark Matter Crystal step ({bp and bp['to']})")
    for s in plan["steps"]:
        if s["machineClass"] not in VARIABLE:
            continue
        vp = recipes[s["recipeClass"]].get("variablePower")
        if not vp:
            bad.append(f"{s['recipe']}: no variable power in the game data"); continue
        f = s["machines"] * s["clock"] ** 1.321928
        avg, peak = (vp["min"] + vp["max"]) / 2 * f, vp["max"] * f
        tol = lambda v: 0.005 * v + 0.15
        if abs(s["powerMW"] - avg) > tol(avg):
            bad.append(f"{s['recipe']}: powerMW {s['powerMW']}, want {avg:.1f}")
        if "powerMaxMW" not in s or abs(s["powerMaxMW"] - peak) > tol(peak):
            bad.append(f"{s['recipe']}: powerMaxMW {s.get('powerMaxMW')}, want {peak:.1f}")
    return bad


def main(argv):
    gd, out = argv[1], argv[2]
    os.makedirs(out, exist_ok=True)
    recipes = json.load(open(gd))["gameData"]["recipes"]
    ok = 0
    for item, rate, extra in CASES:
        slug = re.sub(r"[^a-z0-9]+", "-", item.lower()).strip("-") + ("-alt" if "--alternates" in extra else "")
        path = os.path.join(out, slug + ".json")
        if os.path.exists(path):
            os.remove(path)
        r = subprocess.run([sys.executable, "-I", os.path.join(PLANNER, "solve.py"), gd, item, str(rate), path, "--tier", "9", "--mam", "all"] + extra,
                           capture_output=True, text=True)
        bad = []
        if r.returncode != 0 or not os.path.exists(path):
            bad.append(f"solve.py exit {r.returncode}: {(r.stdout + r.stderr)[-300:]}")
        else:
            plan = json.load(open(path))
            g = verify.g1(plan)
            json.dump({"G1 plan": g}, open(os.path.join(out, slug + "-g1.json"), "w"), indent=1)
            if not g["pass"]:
                bad.append("G1: " + "; ".join(c["name"] + ": " + c["detail"] for c in g["checks"] if not c["pass"] and c["hard"])[:400])
            fl = [x["item"] for x in plan.get("surplus", [])] + [e["item"] for e in plan.get("exports", []) if e.get("fluid")]
            if fl:
                bad.append("fluid or other left over / exported: " + ", ".join(fl))
            bad += case_checks(item, extra, plan, recipes)
        t = (json.load(open(path)).get("totals") if os.path.exists(path) else None) or {}
        line = f"{item} {rate:g}{' ' + ' '.join(extra) if extra else ''}: "
        if bad:
            print(line + "FAIL: " + " | ".join(bad))
        else:
            ok += 1
            print(line + f"ok ({t.get('machines')} machines, {t.get('powerMW')} MW, peak {t.get('powerMaxMW')} MW)")
    print(f"matrix: {ok}/{len(CASES)} ok")
    sys.exit(0 if ok == len(CASES) else 1)


if __name__ == "__main__":
    main(sys.argv)
