"""Re-solve a solver plan with its own settings and compare (WP2 of the planner upgrade: old plans must not change).
Usage: python3 -I studies/plan-diff.py <sf-game-data.json> <plan.json>
Takes the plan's target, rate, tier (or the save's unlock basis: unlocks.json next to the run), MAM research, alternates,
bought, external and extra products, by-product policies, module size and limits, runs solve.py again and prints
'<plan>: same' when the recipes, machine counts and clocks are equal and every raw draw is within 0.01/min, else
'<plan>: differs: ...' (exit 1). A plan without the MAM setting (older plans) takes it from the run's masterplan.json.
"""
import json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
PLANNER = os.path.dirname(HERE)
sys.path.insert(0, PLANNER)
import techlevel  # noqa: E402

RAW_TOL = 0.01 + 1e-9


def args_of(plan, path):
    s = plan.get("solver") or {}
    a = [plan["target"], repr(float(plan["ratePerMin"]))]
    a += ["--alternates", s.get("alternates") or "none"]
    if s.get("unlocks") == "save":
        u = techlevel.find_unlocks("unlocks.json", os.path.dirname(os.path.abspath(path)))
        if not u:
            raise SystemExit(f"{path}: the plan uses the save's unlocks, but no unlocks.json was found above it")
        a += ["--unlocks", u]
    elif s.get("tier") is not None:
        mam = s.get("mam")
        if mam is None:   # older plans: the run's masterplan.json knows the MAM research
            mp = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(path))), "masterplan.json")
            mam = json.load(open(mp))["meta"].get("mam", "none") if os.path.exists(mp) else "none"
            if isinstance(mam, list):
                mam = ",".join(mam) or "none"
        a += ["--tier", str(s["tier"]), "--mam", mam or "none"]
    for key, flag in (("buy", "--buy"), ("external", "--external")):
        if s.get(key):
            a += [flag, ",".join(s[key])]
    if s.get("also"):
        a += ["--also", ",".join(f"{k}={v!r}" for k, v in s["also"].items())]
    if s.get("byproducts"):
        a += ["--byproducts", ",".join(f"{k}={v}" for k, v in s["byproducts"].items())]
    if s.get("transmute"):
        a += ["--transmute"]
    if s.get("hall"):
        a += ["--hall"]
    if s.get("moduleSize"):
        a += ["--module-size", str(s["moduleSize"])]
    if s.get("limits"):
        a += ["--limits", ",".join(f"{k}={v!r}" for k, v in s["limits"].items())]
    return a


def compare(old, new):
    diffs = []
    so = {s["recipeClass"]: s for s in old["steps"]}
    sn = {s["recipeClass"]: s for s in new["steps"]}
    for k in sorted(set(so) | set(sn)):
        if k not in sn:
            diffs.append(f"recipe {so[k]['recipe']} dropped")
        elif k not in so:
            diffs.append(f"recipe {sn[k]['recipe']} added")
        else:
            a, b = so[k], sn[k]
            if a["machines"] != b["machines"] or abs(a["clock"] - b["clock"]) > 1e-4:
                diffs.append(f"{a['recipe']}: {a['machines']} x {a['clock']} -> {b['machines']} x {b['clock']}")
    ro = {r["item"]: r["perMin"] for r in old.get("raw", [])}
    rn = {r["item"]: r["perMin"] for r in new.get("raw", [])}
    for k in sorted(set(ro) | set(rn)):
        if abs(ro.get(k, 0.0) - rn.get(k, 0.0)) > RAW_TOL:
            diffs.append(f"raw {k}: {ro.get(k, 0.0)} -> {rn.get(k, 0.0)}")
    return diffs


def main(argv):
    gd, path = argv[1], argv[2]
    plan = json.load(open(path))
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "plan.json")
        r = subprocess.run([sys.executable, "-I", os.path.join(PLANNER, "solve.py"), gd] + args_of(plan, path)[:2] + [out] + args_of(plan, path)[2:],
                           capture_output=True, text=True)
        if r.returncode != 0 or not os.path.exists(out):
            print(f"{path}: differs: solve.py failed: {(r.stdout + r.stderr)[-300:]}"); sys.exit(1)
        new = json.load(open(out))
    diffs = compare(plan, new)
    print(f"{path}: " + ("differs: " + "; ".join(diffs) if diffs else "same"))
    sys.exit(1 if diffs else 0)


if __name__ == "__main__":
    main(sys.argv)
