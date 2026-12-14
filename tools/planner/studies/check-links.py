"""Check a base run's transport sizing and technology (docs/13 principle 3; WP1 of the planner upgrade).
Usage: python3 -I studies/check-links.py <base-run-dir>
Checks, independent of the planners' own bookkeeping:
  - every belt (and pipe) link tier is the cheapest unlocked one that carries min(flow x growth, top tier), and parallel
    top-tier runs appear only when the flow itself is above the top tier;
  - every tier anywhere in the run (links, miners, collectors, every layout's belts, lifts, risers, pipes and pumps) is in the
    run's unlock basis (masterplan.json meta.unlocks: the tier, or the save), and so is every building class the blueprints hold
    (tile-bp-summary.json blueprintClasses: foundations, signs, walls and the other AWESOME shop items too; classes no
    schematic unlocks, such as the integrated station track, are parts of another building and not checked);
  - no fluid rides a belt, truck, drone or freight wagon;
  - every miner's clock is extraction / (miner rate x purity), and the miner is the cheapest one that covers
    min(extraction x growth, top miner x purity).
Prints 'check-links: ok' or the failures, and exits 1 on failure. The game data: SF_GAME_DATA, else the references copy.
"""
import glob, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PLANNER = os.path.dirname(HERE)
sys.path.insert(0, PLANNER)
import techlevel  # noqa: E402

PURITY = {"impure": 0.5, "normal": 1.0, "pure": 2.0}
GROWTH_DEFAULT = 2.0
TIERED = ("Build_ConveyorBelt", "Build_ConveyorLift", "Build_Pipeline", "Build_PipelinePump", "Build_MinerMk")


def main(argv):
    run = argv[1]
    mp = json.load(open(os.path.join(run, "masterplan.json")))
    gdp = os.environ.get("SF_GAME_DATA") or os.path.join(PLANNER, "../../references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json")
    gd = json.load(open(gdp))["gameData"]
    meta = mp["meta"]
    tl = techlevel.from_meta(gd, meta, run)
    items = {**gd.get("resources", {}), **gd["items"]}
    form = {v.get("displayName"): (v.get("form") or "solid") for v in items.values()}
    fails = []
    gcfg = meta.get("growth", GROWTH_DEFAULT)

    def growth(item):
        g = (gcfg.get(item, gcfg.get("*", GROWTH_DEFAULT)) if isinstance(gcfg, dict) else gcfg)
        return max(1.0, float(g))
    belts, pipes, miners = tl["belts"], tl["pipes"], tl["miners"]
    unlockable = {techlevel.build_class(b) for x in techlevel.schematic_list(gd) for b in x.get("unlocksBuildings", [])}
    B = {k: {t["tier"] for t in tl[k]} for k in ("belts", "lifts", "pipes", "pumps", "miners")}

    def by_need(table, flow, g):
        top = table[-1]["rate"]
        t = techlevel.tier_for(table, min(flow * g, top))
        n = max(1, math.ceil(flow / top - 1e-9)) if flow > top + 1e-6 else 1
        return (t if n == 1 else table[-1]), n

    # --- links: tier by need, tiers in the basis, no fluid off the pipes ---
    nlinks = 0
    for l in mp["links"]:
        nlinks += 1
        for it in l["items"]:
            fl = form.get(it["item"], "solid") not in ("solid", "RF_SOLID")
            if fl and l["mode"] in ("belt", "truck", "drone"):
                fails.append(f"{l['id']}: fluid {it['item']} rides a {l['mode']}")
            if fl and l["mode"] == "train" and not (l.get("platform") == "fluid" or it.get("wagon") == "fluid" or l.get("fluid")):
                fails.append(f"{l['id']}: fluid {it['item']} rides a freight wagon")
            if not fl and l["mode"] == "pipe":
                fails.append(f"{l['id']}: solid {it['item']} in a pipe")
        if l["mode"] in ("belt", "pipe"):
            key, table = ("belts", belts) if l["mode"] == "belt" else ("pipes", pipes)
            runs = l.get(key) or []
            if not runs:
                fails.append(f"{l['id']}: {l['mode']} link without its {key} list")
            for b in runs:
                rate = (sum(i["rate"] for i in l["items"]) if l.get("mixed") and b["item"] == "mixed"   # a collector belt: the total flow
                        else next((i["rate"] for i in l["items"] if i["item"] == b["item"]), None))
                if rate is None:
                    fails.append(f"{l['id']}: {b['item']} on a {l['mode']} but not in the link's items"); continue
                g = growth(b["item"])
                t, n = by_need(table, rate, g)
                if b["tier"] != t["tier"] or b["count"] != n:
                    fails.append(f"{l['id']} {b['item']} {rate:g}/min x growth {g:g}: {b['count']} x {b['tier']}, expected {n} x {t['tier']}")
                if b["tier"] not in B[key]:
                    fails.append(f"{l['id']} {b['item']}: {l['mode']} {b['tier']} not in the basis")
        for p in l.get("pumps", []):
            if p.get("tier") not in B["pumps"]:
                fails.append(f"{l['id']}: pump {p.get('tier')} not in the basis")
    # --- miners: clock and tier by need ---
    nminers = 0
    for s in mp["sites"]:
        for n in s.get("nodes", []):
            nminers += 1
            p = PURITY.get(n["purity"], 1.0)
            if n.get("fluid"):   # oil: an Oil Extractor (120 m3/min at 100 %), unlocked, at clock = rate / (120 x purity), a pipe collector
                ok = n.get("minerClass") in tl["buildings"]
                if not ok:
                    fails.append(f"{s['id']} {n['id']}: {n.get('miner')} not in the basis")
                want = n["rate"] / (120.0 * p)
                if abs(n["clock"] - want) > 1e-3 + 1e-3 * want:
                    fails.append(f"{s['id']} {n['id']}: clock {n['clock']} but {n['rate']}/min at {n['purity']} is {want:.4f}")
                if n.get("collectorTier") and n["collectorTier"] not in B["pipes"]:
                    fails.append(f"{s['id']} {n['id']}: collector pipe {n['collectorTier']} not in the basis")
                continue
            m = next((x for x in miners if x["tier"] == n.get("miner")), None)
            if m is None:
                fails.append(f"{s['id']} {n['id']}: miner {n.get('miner')} not in the basis"); continue
            want = n["rate"] / (m["rate"] * p)
            if abs(n["clock"] - want) > 1e-3 + 1e-3 * want:
                fails.append(f"{s['id']} {n['id']}: clock {n['clock']} but {n['rate']}/min on a {m['tier']} at {n['purity']} is {want:.4f}")
            if n["clock"] > 1.0 + 1e-6:
                fails.append(f"{s['id']} {n['id']}: clock {n['clock']} over 100 %")
            g = growth(n["item"])
            need = min(n["rate"] * g, miners[-1]["rate"] * p) / p
            best = techlevel.tier_for(miners, need)
            if best["tier"] != m["tier"]:
                fails.append(f"{s['id']} {n['id']}: {n['rate']}/min x growth {g:g} on a {n['purity']} node needs a {best['tier']}, planned {m['tier']}")
            if n.get("collectorTier") and n["collectorTier"] not in B["belts"]:
                fails.append(f"{s['id']} {n['id']}: collector {n['collectorTier']} not in the basis")
    # --- every layout of the run: belts, lifts, risers, pipes, pumps, miners in the basis ---
    sids = {s["id"] for s in mp["sites"]}   # only this plan's sites (an output folder may hold older runs' sites)
    lays = sorted(p for p in glob.glob(os.path.join(run, "facilities", "*", "layout.json")) + glob.glob(os.path.join(run, "production", "*", "layout.json"))
                  if os.path.basename(os.path.dirname(p)) in sids)
    nparts = 0
    for lp in lays:
        lay = json.load(open(lp))
        site = os.path.basename(os.path.dirname(lp))
        for f in lay["floors"]:
            for b in f.get("belts", []):
                nparts += 1
                if b.get("tier") not in B["belts"]:
                    fails.append(f"{site}: belt {b['id']} {b.get('tier')} not in the basis")
            for lf in f.get("lifts", []) + f.get("risers", []):
                nparts += 1
                if lf.get("tier") not in B["lifts"]:
                    fails.append(f"{site}: lift {lf.get('machine') or lf.get('stream')} {lf.get('tier')} not in the basis")
            for p in f.get("pipes", []):
                nparts += 1
                if p.get("tier") not in B["pipes"]:
                    fails.append(f"{site}: pipe {p['id']} {p.get('tier')} not in the basis")
                cap = next((t["rate"] for t in pipes if t["tier"] == p.get("tier")), 0)
                if p.get("rate", 0) > cap + 1e-6:
                    fails.append(f"{site}: pipe {p['id']} {p.get('rate')} m3/min over {p.get('tier')}")
            for nd in f.get("fluidNodes", []):
                if nd.get("kind") == "pump":
                    nparts += 1
                    if nd.get("tier") not in B["pumps"] or nd.get("class") not in {t["class"] for t in tl["pumps"]}:
                        fails.append(f"{site}: pump {nd.get('class')} {nd.get('tier')} not in the basis")
            for m in f.get("machines", []):
                if m.get("class", "").startswith("Build_MinerMk") and m["class"] not in {t["class"] for t in miners}:
                    fails.append(f"{site}: {m['tag']} {m['class']} not in the basis")
        # the blueprints written from it: every building class they hold (all of them when tile-bp lists the classes per file)
        sj = os.path.join(os.path.dirname(lp), "bp", "tile-bp-summary.json")
        if os.path.exists(sj):
            bp = json.load(open(sj))
            per_file = bp.get("blueprintClasses") or {}
            used = {c for v in per_file.values() for c in v} or (set(bp.get("templates", {})) | {k for k in (bp.get("totals") or {}) if isinstance(k, str)})
            for c in sorted(used):
                if c in tl["buildings"] or not c.startswith("Build_") or (not per_file and not c.startswith(TIERED)) or c not in unlockable:
                    continue
                fails.append(f"{site}: blueprint holds {c}, not in the basis")
    print(f"check-links: {nlinks} links, {nminers} miners, {len(lays)} layouts ({nparts} belts, lifts, pipes and pumps); basis {tl['basis']}"
          f" (belts {', '.join(sorted(B['belts']))}; pipes {', '.join(sorted(B['pipes'])) or '-'}; pumps {', '.join(sorted(B['pumps'])) or '-'}; miners {', '.join(sorted(B['miners']))})")
    if fails:
        for f in fails:
            print("FAIL", f)
        print(f"check-links: {len(fails)} failure(s)")
        sys.exit(1)
    print("check-links: ok")


if __name__ == "__main__":
    main(sys.argv)
