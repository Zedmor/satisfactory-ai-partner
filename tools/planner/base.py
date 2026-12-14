"""Whole-base pipeline: master plan -> facilities (power, storage, outposts) -> production plants -> gates, in one run.
Usage: python3 -I base.py <sf-game-data.json> <base.json> <outdir> [--thorough] [--evals 300] [--floors 1-4] [--blueprints] [--skip-production] [--site F-HMF]
                         [--drawings] [--save <file.sav>] [--unlocks <unlocks.json>] [--viewer <viewer-run-dir>] [--terrain <viewer-run-dir>]
Effort: fast by default (300 optimizer evaluations); --thorough is the old search (1500), for a final plan. --evals
overrides either. Both try up to 6 candidates against G4. Fast plans are a little less compact; the gates are the same.
Unlock basis: base.json "unlocks": "tier" (default: the tier and the named MAM research) or "save" (only what the save has
bought; needs --save, which runs save-info.mjs --unlocks once into <outdir>/unlocks.json, or --unlocks <file>). --unlocks
alone also selects the save basis. Every stage reads the same basis (masterplan.json meta.unlocks). No log line or output
holds the save's path: it is written as <save>.
--viewer (else --terrain) also tells the master plan which nodes the save already mines (the viewer run's world.json; used
with base.json "existing": {"usedNodes": "exclude"}, which warns without it).
--skip-production plans the master plan, the facilities (outposts, hub, power plant), the site plan (production sites with
the master plan's estimated footprint) and the project, but lays out no production plant.
Plans without a hub ("hub": "none"), with grid power, external inputs, a factory's own nodes and water at the site are
master plan v2 (masterplan.py docstring); the summary lists the power source, the external inputs, own nodes and water.
--blueprints also runs tile-bp.mjs on every site (<site>/bp/) and adds gate G4 (offline blueprint verification).
Use --blueprints --native-costs to price every issued stamp in its game header.
--drawings runs cad.py on every site (<site>/cad/) and the regional site plan (<outdir>/site-cad/), and adds gate G3.
Every run ends with the project plan (project.mjs: work packages, bill of materials, construction stages -> project.json,
project.md); --save checks each stage's materials against the save's storage. --viewer puts the plan on the 3D map
(tools/viewer/plans.mjs into that viewer run; reload the page).
Few blueprints: every plant is optimised for build materials (with the ground fill under its slab: --terrain, or the
--viewer run, gives the ground slope at each site) and for new blueprints (tile designs not already planned in this base:
facilities first, then the plants one by one). After --blueprints, library.mjs collects every distinct blueprint of the
base once into <outdir>/library/ with its bill of materials and where each one is placed.

Steps (every step reads the technology level from base.json, so nothing locked is planned):
  1. masterplan.py  -> <outdir>/masterplan.json, plans/<F>.json             (G0)
  2. facility.py    -> <outdir>/facilities/<SITE>/layout.json             (G2 facility)
  3. per production site: optimize.py (rank-1 candidate) -> layout.py -> verify.py
                    -> <outdir>/production/<F>/{candidates,spec,layout,gates}.json   (G1, G2 layout)
     or the block route (base.json factory "layout": "block", or "auto" when the plan has a fluid stream, a multi-product
     step or a machine without hall port data): block.py -> verify.py --facility --plan
                    -> <outdir>/production/<F>/{layout,gates}.json              (G1, G2 facility)
     "layout": "hall" with such a plan is recorded as an error instead of building a wrong hall.
  4. siteplan.py: real footprints in the world; overlaps, 16 m roads and covered resource nodes are fixed by moving
     hub-ring sites (without a hub: from the centre of the base outward) to the nearest free spot and re-planning with
     those positions (base-resolved.json); sites with a position in base.json stay fixed  (G0 site plan)
  5. <outdir>/base-summary.json and base-summary.md: every gate and site, plus what is left to build by hand.
Blueprints (tile-bp.mjs), drawings (cad.py) and the LLM review run per site afterwards, as for a single plant.
"""
import json, math, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable


def opt(argv, k, d):
    return argv[argv.index(k) + 1] if k in argv else d


class Log:
    """base-log.txt with the save's path replaced by <save> in every line (the path holds a private folder id)."""
    def __init__(self, path, secrets=()):
        self.f = open(path, "w")
        self.secrets = sorted({s_ for x in secrets if x for s_ in (x, os.path.abspath(x), os.path.realpath(x), os.path.dirname(os.path.abspath(x)))
                               if len(s_) > 3}, key=len, reverse=True)

    def scrub(self, text):
        for x in self.secrets:
            text = text.replace(x, "<save>")
        return text

    def write(self, text):
        self.f.write(self.scrub(text))


def run(args, log, env=None):
    r = subprocess.run([PY, "-I"] + args, capture_output=True, text=True, env=env)
    log.write("$ " + " ".join(args) + "\n" + r.stdout[-4000:] + r.stderr[-4000:] + "\n")
    if r.returncode != 0:
        raise RuntimeError(log.scrub(f"{os.path.basename(args[0])} failed: {(r.stderr or r.stdout)[-800:]}"))
    return r.stdout


def ground_slope(terrain_dir, x, y, r=150.0):
    """Ground slope (gx, gy) in metres per metre, east and north (layout frame), fitted to the viewer's approximate terrain
    within r metres of a site; None when there is no terrain."""
    tj = os.path.join(terrain_dir or "", "terrain.json")
    if not terrain_dir or not os.path.exists(tj):
        return None
    import numpy as np
    t = json.load(open(tj))
    h = np.fromfile(os.path.join(terrain_dir, t.get("file", "terrain.bin")), dtype=np.float32).reshape(t["ny"], t["nx"])   # rows north to south
    xs = np.linspace(t["west"], t["east"], t["nx"]); ys = np.linspace(t["north"], t["south"], t["ny"])
    jx = np.where(np.abs(xs - x) <= r)[0]; iy = np.where(np.abs(ys - y) <= r)[0]
    if len(jx) < 3 or len(iy) < 3:
        return None
    X, Y = np.meshgrid(xs[jx], ys[iy]); Z = h[np.ix_(iy, jx)]
    A = np.c_[X.ravel() - x, Y.ravel() - y, np.ones(X.size)]
    (gx, gyw, _), *_ = np.linalg.lstsq(A, Z.ravel(), rcond=None)
    return round(float(gx), 3), round(float(-gyw), 3)   # world y runs south; layout y runs north


def orient_block(model, site, game_yaw):
    """Rotate a free-standing process block around its centre in game XY.

    The drawing's positive Y points north, so its angle has the opposite sign.
    Local machines and stamp geometry stay unchanged. The whole issue must be
    turned by game_yaw at placement.
    """
    facility = model["facility"]
    meta = model["meta"]["facility"]
    if (game_yaw not in (-90, 90, 180) or not site.get("fixed") or
            meta["origin"].get("anchored") or facility.get("handPlaced") or
            site.get("nodes") or site.get("water") or facility.get("worldPad")):
        raise RuntimeError("fieldYaw requires a fixed standalone block with external feeds and a quarter or half turn")
    length, width = model["building"]["length"], model["building"]["width"]
    x, y = site["x"], site["y"]
    cos, sin = {-90: (0,-1), 90: (0,1), 180: (-1,0)}[game_yaw]
    ox = x - (cos*length + sin*width)/2
    oy = y - (sin*length - cos*width)/2
    meta["origin"].update(worldX=ox, worldY=oy)
    meta["world"].update(yaw=-game_yaw)
    dx, dy = (length/2, width/2) if cos else (width/2, length/2)
    facility["worldPad"] = dict(x0=x-dx, x1=x+dx, y0=y-dy, y1=y+dy)
    facility["fieldYaw"] = game_yaw


def gate_line(g):
    return {"pass": g["pass"], "failed": [c["name"] for c in g["checks"] if not c["pass"] and c["hard"]], "warnings": g["warnings"]}


def main(argv):
    gd_path, base_path, out = argv[1], argv[2], argv[3]
    os.makedirs(out, exist_ok=True)
    base = json.load(open(base_path))
    tier, mam = str(base.get("tier", 9)), base.get("mam", "none")
    if isinstance(mam, list):
        mam = ",".join(mam) or "none"
    thorough = "--thorough" in argv
    evals, only = opt(argv, "--evals", "1500" if thorough else "300"), opt(argv, "--site", None)
    terrain = opt(argv, "--terrain", opt(argv, "--viewer", None))   # the viewer run's approximate terrain gives each site's ground slope
    # small early plants are hand-built: keep them low (1-2 floors) until the designer is unlocked
    floors = opt(argv, "--floors", "1-4")
    save = opt(argv, "--save", None)
    log = Log(os.path.join(out, "base-log.txt"), [save])
    P = lambda f: os.path.join(HERE, f)
    os.environ["SF_GAME_DATA"] = os.path.abspath(gd_path)   # every stage (verify.py, project.mjs, tile-bp) reads the same game data
    # --- unlock basis: the tier, or what the save has bought (<out>/unlocks.json, written once) ---
    ufile, basis = None, "tier"
    if base.get("unlocks", "tier") == "save" or "--unlocks" in argv:
        ufile = os.path.join(out, "unlocks.json")
        if "--unlocks" in argv:
            import shutil
            if os.path.abspath(opt(argv, "--unlocks", "")) != os.path.abspath(ufile):
                shutil.copyfile(opt(argv, "--unlocks", ""), ufile)
        elif save:
            r = subprocess.run(["node", P("save-info.mjs"), save, "--unlocks", ufile], capture_output=True, text=True)
            log.write(f"$ node save-info.mjs {save} --unlocks {ufile}\n{r.stdout[-1500:]}{r.stderr[-1500:]}\n")
            if r.returncode != 0 or not os.path.exists(ufile):
                print(json.dumps({"pass": False, "error": log.scrub(f"save-info.mjs --unlocks failed: {(r.stderr or r.stdout)[-300:]}")})); sys.exit(1)
        else:
            print(json.dumps({"pass": False, "error": 'base.json has "unlocks": "save": give the save with --save <file.sav> (or --unlocks <file>)'})); sys.exit(1)
        planned = base.get("plannedUnlocks") or []   # research the project buys before it is built (by display name)
        if planned:
            u = json.load(open(ufile))
            gdj = json.load(open(gd_path)); G = gdj.get("gameData", gdj)
            S = G["schematics"] if isinstance(G["schematics"], list) else list(G["schematics"].values())
            for nm in planned:
                x = next((x for x in S if x.get("displayName") == nm or x.get("className") == nm), None)
                if not x:
                    print(json.dumps({"pass": False, "error": f"plannedUnlocks: no schematic named {nm!r}"})); sys.exit(1)
                if x["className"] not in u["schematics"]:
                    u["schematics"].append(x["className"])
                for k in list((u.get("notBought") or {}).keys()):
                    u["notBought"][k] = [n for n in u["notBought"][k] if n != x.get("displayName")]
            u["planned"] = planned
            json.dump(u, open(ufile, "w"), indent=1)
            log.write(f"planned unlocks added to the save basis: {', '.join(planned)}\n")
        sys.path.insert(0, HERE)
        import techlevel
        ub = techlevel.load_unlocks(ufile)
        tier, basis = str(ub["tier"]), "save"
    summary = {"name": base.get("name"), "tier": int(tier), "sites": {}, "gates": {},
               "unlocks": {"basis": basis, **({"file": "unlocks.json", "session": ub.get("session"), "tier": ub["tier"],
                                               "schematics": len(ub["schematics"]), "mam": len(ub.get("mam", [])),
                                               "alternates": len(ub.get("alternateRecipes", []))} if basis == "save" else {"tier": int(tier), "mam": mam})}}
    ulock = ["--unlocks", ufile] if ufile else []
    # nodes the save already mines: the viewer run's world.json (--viewer, else --terrain)
    exist = []
    vdir = opt(argv, "--viewer", None) or opt(argv, "--terrain", None)
    if vdir and os.path.exists(os.path.join(vdir, "world.json")):
        exist = ["--existing", vdir]
    elif (base.get("existing") or {}).get("usedNodes") == "exclude":
        summary.setdefault("warnings", []).append("existing.usedNodes 'exclude' needs the viewer run (--viewer or --terrain with world.json): "
                                                  "nodes the save already mines are not excluded")
        log.write("warning: " + summary["warnings"][-1] + "\n")

    def chain(bp):
        summary["sites"] = {}
        run([P("masterplan.py"), gd_path, bp, out] + ulock + exist, log)
        mp = json.load(open(os.path.join(out, "masterplan.json")))
        run([P("verify.py"), "--masterplan", os.path.join(out, "masterplan.json"), os.path.join(out, "gates-G0.json")], log)
        summary["gates"]["G0 master plan"] = gate_line(json.load(open(os.path.join(out, "gates-G0.json")))["G0 master plan"])
        summary["designer"], summary["belt"] = mp["meta"].get("designer"), mp["meta"].get("belt")
        fl = floors if (summary["designer"] or "--floors" in argv) else "1-2"
        ub = mp["meta"].get("tiers", {}).get("buildings")
        if ub and "Build_FoundationPassthrough_Lift_C" not in ub and fl != "1-1":   # no floor holes: lifts cannot pass a floor
            log.write("the basis has no Conveyor Lift Floor Hole: halls get one floor\n")
            fl = "1-1"

        fdir = os.path.join(out, "facilities")
        run([P("facility.py"), gd_path, os.path.join(out, "masterplan.json"), fdir], log)
        designs = set()   # tile designs already planned in this base: a plant that reuses them adds no new blueprint
        libf = os.path.join(out, "designs.json")
        for s in mp["sites"]:
            if s["kind"] in ("production", "source", "station", "yard") or (only and s["id"] != only):
                continue
            lay = os.path.join(fdir, s["id"], "layout.json")
            g = os.path.join(fdir, s["id"], "gates.json")
            run([P("verify.py"), "--facility", gd_path, lay, g], log)
            m = json.load(open(lay)); st = m["stats"]
            designs.update(t.get("design") for t in m["tiles"] if t.get("design"))
            summary["sites"][s["id"]] = {"kind": s["kind"], "size": [st["building"]["lengthM"], st["building"]["widthM"], st["building"]["heightM"]],
                                         "tiles": st["tiles"]["count"], "machines": st["elements"]["machines"],
                                         "handPlaced": len(m["facility"].get("handPlaced", [])), "G2": gate_line(json.load(open(g))["G2 facility"])}

        env = dict(os.environ, SF_GAME_DATA=gd_path)
        fac_cfg = {f_["id"]: f_ for f_ in json.load(open(bp)).get("factories", []) if f_.get("id")}   # base.json "layout" per factory
        for s in mp["sites"]:
            if s["kind"] != "production" or "--skip-production" in argv or (only and s["id"] != only):
                continue
            d = os.path.join(out, "production", s["id"]); os.makedirs(d, exist_ok=True)
            plan = os.path.join(out, "plans", s["id"] + ".json")
            cand = os.path.join(d, "candidates.json")
            json.dump(sorted(designs), open(libf, "w"))
            slope = ground_slope(terrain, s["x"], s["y"])
            import layout   # halls take solid, one-product steps only: a fluid plan is a process block (block.py)
            why = layout.block_route_reason(json.load(open(plan)))
            mode = (fac_cfg.get(s["id"]) or {}).get("layout", "auto")
            if mode == "block" or (mode == "auto" and why):
                # the block route: block.py lays out an open-air standard block from the master plan's site, then verify
                # (G1 plan + G2 facility with the block checks)
                try:
                    lay = os.path.join(d, "layout.json")
                    g = os.path.join(d, "gates.json")
                    upgrades = (fac_cfg.get(s["id"]) or {}).get("beltUpgrades", {})
                    extra = ["--belt-upgrades", json.dumps(upgrades)] if upgrades else []
                    run([P("block.py"), gd_path, os.path.join(out, "masterplan.json"), d, "--site", s["id"], *extra], log, env)
                    angle = (fac_cfg.get(s["id"]) or {}).get("fieldYaw", 0)
                    if angle:
                        with open(lay) as src:
                            rotated = json.load(src)
                        orient_block(rotated, s, angle)
                        with open(lay, "w") as target:
                            json.dump(rotated, target, indent=1)
                    run([P("verify.py"), "--facility", gd_path, lay, g, "--plan", plan], log, env)
                    m = json.load(open(lay)); gj = json.load(open(g)); st = m["stats"]
                    tds = {t.get("design") for t in m["tiles"] if t.get("design")}
                    new = tds - designs
                    designs.update(new)
                    summary["sites"][s["id"]] = {"kind": "production", "layout": "block", "item": s.get("item"), "rate": s.get("rate"),
                                                 "size": [st["building"]["lengthM"], st["building"]["widthM"], st["building"]["heightM"]],
                                                 "floors": 1, "tiles": st["tiles"]["count"], "machines": st["elements"]["machines"],
                                                 "blueprints": {"distinct": len(tds), "new": len(new)}, "groundSlope": slope,
                                                 "handPlaced": len(m["facility"].get("handPlaced", [])),
                                                 "why": why or "base.json layout: block",
                                                 "G1": gate_line(gj["G1 plan"]), "G2": gate_line(gj["G2 facility"])}
                except RuntimeError as e:
                    summary["sites"][s["id"]] = {"kind": "production", "layout": "block", "item": s.get("item"), "error": str(e)[-400:]}
                continue
            if why:   # base.json asks for a hall, but a hall cannot take this plan
                log.write(f"{s['id']}: {why}; not building a hall (base.json layout: hall)\n")
                summary["sites"][s["id"]] = {"kind": "production", "item": s.get("item"), "error": f"{why}; base.json asks for a hall (layout: block or auto)"}
                continue
            try:
                run([P("optimize.py"), plan, cand, "--tier", tier, "--mam", mam, "--evals", evals, "--top", "6", "--floors", fl, "--library", libf]
                    + ulock + (["--ground", f"{slope[0]},{slope[1]}"] if slope else []), log, env)
                c = json.load(open(cand))
                if not c.get("candidates"):
                    raise RuntimeError("optimizer returned no candidates")
                lay = os.path.join(d, "layout.json")
                # verify before accepting: with blueprints, the first candidate whose tiles pass G4 offline wins
                # (some tile cuts only show up in the blueprint: a joint with no room, a splitter in the joint gap)
                for ci, best in enumerate(c["candidates"]):
                    json.dump(best["spec"], open(os.path.join(d, "spec.json"), "w"), indent=1)
                    run([P("layout.py"), plan, os.path.join(d, "spec.json"), lay, "--designer", c["designer"].lower()], log)
                    m = json.load(open(lay))
                    if not summary["designer"]:   # tier < 4: the 32 m cut is a build-section plan, not a designer
                        m["stats"]["tiles"]["designer"] = None
                        m["stats"]["tiles"]["note"] = f"no Blueprint Designer at tier {tier}: 32 m build sections, built by hand"
                    bl = m["stats"]["building"]
                    m["meta"]["facility"] = {"kind": "production", "id": s["id"], "site": s["id"], "biome": s.get("biome"), "tier": int(tier),
                                             "mam": mp["meta"].get("mam", mam), "unlocks": mp["meta"].get("unlocks", {"basis": basis}),
                                             "origin": {"worldX": round(s["x"] - bl["lengthM"] / 2, 2), "worldY": round(s["y"] + bl["widthM"] / 2, 2)},
                                             "world": {"x": s["x"], "y": s["y"], "z": s["z"], "yaw": 0}}
                    json.dump(m, open(lay, "w"), indent=1)
                    if "--blueprints" not in argv or not summary["designer"] or ci == len(c["candidates"]) - 1:
                        break
                    import verify
                    rb = subprocess.run(["node", P("tile-bp.mjs"), lay, os.path.join(d, "bp"),
                                         *(["--native-costs"] if "--native-costs" in argv else [])], capture_output=True, text=True)
                    sj = os.path.join(d, "bp", "tile-bp-summary.json")
                    g4 = verify.g4(json.load(open(sj))) if rb.returncode == 0 and os.path.exists(sj) else {"pass": False, "checks": [], "warnings": []}
                    if g4["pass"]:
                        break
                    log.write(f"{s['id']}: candidate {ci + 1} ({best['spec']['name']}) fails G4 offline ({gate_line(g4)['failed']}); trying candidate {ci + 2}\n")
                g = os.path.join(d, "gates.json")
                run([P("verify.py"), plan, lay, g], log)
                gj = json.load(open(g)); st = m["stats"]
                new = {t["design"] for t in m["tiles"]} - designs
                designs.update(new)
                summary["sites"][s["id"]] = {"kind": "production", "item": s.get("item"), "rate": s.get("rate"),
                                             "size": [st["building"]["lengthM"], st["building"]["widthM"], st["building"]["heightM"]],
                                             "floors": len(m["floors"]), "tiles": st["tiles"]["count"], "machines": st["elements"]["machines"],
                                             "blueprints": {"distinct": st["tiles"]["distinct"], "new": len(new)}, "groundSlope": slope,
                                             "materials": best["metrics"].get("materials"), "candidate": ci + 1,
                                             "G1": gate_line(gj["G1 plan"]), "G2": gate_line(gj["G2 layout"])}
            except RuntimeError as e:
                summary["sites"][s["id"]] = {"kind": "production", "item": s.get("item"), "error": str(e)[-400:]}

        return mp, fdir

    # site plan loop: build everything, check the real footprints in the world, move the hub-ring sites that overlap
    # (or cover a resource node they do not mine) to the nearest free spot, and re-plan with those positions fixed
    sys.path.insert(0, HERE)
    import siteplan
    gd_all = json.load(open(gd_path))
    bp = base_path
    for it in range(4):
        try:
            mp, fdir = chain(bp)
        except RuntimeError as e:   # the master plan (or a facility) failed: say so on the last line, as every run does
            print(json.dumps({"pass": False, "error": log.scrub(str(e))[-700:]})); sys.exit(1)
        _, fps, nodes, sg = siteplan.run(gd_all, out, vdir=terrain)
        summary["gates"]["G0 site plan"] = {"pass": sg["pass"], "failed": sg["failed"], "warnings": sg["warnings"]}
        summary["sitePlanIterations"] = it + 1
        if sg["pass"] and not any(w.startswith("site clearance") for w in sg["warnings"]) or it == 3:
            break
        user_fixed = {f["id"] for f in base.get("factories", []) if f.get("at")} | ({"PP-1"} if isinstance(base.get("power", {}).get("site"), list) else set()) \
            | ({"HUB"} if isinstance(base.get("hub"), list) else set()) | {s_["id"] for s_ in mp["sites"] if s_.get("fixed")}
        fixed = {f["id"] for f in fps if f["kind"] == "outpost"} | user_fixed
        # sites move outward from the hub (without a hub: from the centre of the base), nearest first
        hub = next((f for f in fps if f["id"] == "HUB"), None)
        cx0, cy0 = (hub["cx"], hub["cy"]) if hub else (sum(f["cx"] for f in fps) / len(fps), sum(f["cy"] for f in fps) / len(fps))
        order = (["HUB"] if hub else []) + sorted([f["id"] for f in fps if f["id"] not in fixed and f["id"] != "HUB"],
                                                  key=lambda i: math.hypot(next(f for f in fps if f["id"] == i)["cx"] - cx0, next(f for f in fps if f["id"] == i)["cy"] - cy0))
        order = [i for i in order if i not in fixed]
        moves = siteplan.resolve(fps, nodes, fixed, order)
        if not moves:
            break
        nb = json.loads(json.dumps(json.load(open(bp))))
        pos = {s["id"]: [s["x"], s["y"], s["z"]] for s in mp["sites"]}
        pos.update(moves)
        if "HUB" in pos:
            nb["hub"] = pos["HUB"]
        if not nb.get("factories"):   # derived from the targets: write them out so each can carry its position
            nb["factories"] = [{"id": s_["id"], "item": s_["item"], **({"buy": s_["buy"]} if s_.get("buy") else {})}
                               for s_ in mp["sites"] if s_["kind"] == "production"]
        for f in nb["factories"]:
            f["at"] = pos.get(f["id"], f.get("at"))
        if "PP-1" in pos:
            nb.setdefault("power", {})["site"] = pos["PP-1"]
        # positions written here are the site plan's, not the user's: the master plan keeps them movable ("fixed" only for base.json's own)
        nb["_sitePlan"] = {"iteration": it + 1, "moved": moves, "placed": sorted(set(pos) - user_fixed)}
        bp = os.path.join(out, "base-resolved.json")
        json.dump(nb, open(bp, "w"), indent=1)
        log.write(f"site plan iteration {it + 1}: moved {moves}\n")

    # blueprints (G4): tile-bp for every site, offline verification; skipped before the designer is unlocked
    if "--blueprints" in argv and summary["designer"]:
        import verify
        for s in mp["sites"]:
            sid = s["id"]
            if sid not in summary["sites"] or "error" in summary["sites"][sid]:
                continue
            d = os.path.join(out, "production" if s["kind"] == "production" else "facilities", sid)
            flags = ["--native-costs"] if "--native-costs" in argv else []
            r = subprocess.run(["node", P("tile-bp.mjs"), os.path.join(d, "layout.json"), os.path.join(d, "bp"), *flags], capture_output=True, text=True)
            log.write(f"$ node tile-bp.mjs {sid} {' '.join(flags)}\n{r.stdout[-2000:]}{r.stderr[-2000:]}\n")
            sj = os.path.join(d, "bp", "tile-bp-summary.json")
            if r.returncode != 0 or not os.path.exists(sj):
                summary["sites"][sid]["G4"] = {"pass": False, "failed": [log.scrub(f"tile-bp failed: {(r.stderr or r.stdout)[-300:]}")], "warnings": []}
                continue
            summary["sites"][sid]["G4"] = gate_line(verify.g4(json.load(open(sj))))
        # one library for the whole base: every distinct blueprint once, its materials and where it goes
        r = subprocess.run(["node", P("library.mjs"), out], capture_output=True, text=True)
        log.write(f"$ node library.mjs\n{r.stdout[-2000:]}{r.stderr[-2000:]}\n")
        if r.returncode == 0:
            summary["library"] = json.loads(r.stdout.strip().splitlines()[-1])
    # drawings (G3): GA, key plan and 3D per site, plus the regional site plan
    if "--drawings" in argv:
        import verify
        for s in mp["sites"]:
            sid = s["id"]
            if sid not in summary["sites"] or "error" in summary["sites"][sid]:
                continue
            d = os.path.join(out, "production" if s["kind"] == "production" else "facilities", sid)
            try:
                run([P("cad.py"), os.path.join(d, "layout.json"), os.path.join(d, "cad")], log)
                summary["sites"][sid]["G3"] = gate_line(verify.g3(json.load(open(os.path.join(d, "cad", "cad-summary.json")))))
            except (RuntimeError, OSError) as e:
                summary["sites"][sid]["G3"] = {"pass": False, "failed": [f"cad.py failed: {str(e)[-300:]}"], "warnings": []}
        try:
            run([P("cad.py"), "--masterplan", os.path.join(out, "masterplan.json"), os.path.join(out, "site-cad")], log)
            summary["gates"]["G3 site plan"] = gate_line(verify.g3(json.load(open(os.path.join(out, "site-cad", "cad-summary.json")))))
        except (RuntimeError, OSError) as e:
            summary["gates"]["G3 site plan"] = {"pass": False, "failed": [f"cad.py --masterplan failed: {str(e)[-300:]}"], "warnings": []}
    summary["linkBelts"] = sorted({b["tier"] for l in mp["links"] for b in l.get("belts", [])}, key=lambda t: int(t[2:]))   # tiers by need
    # power source, the factories' external inputs and own nodes (master plan v2)
    pw = mp["power"]
    summary["power"] = {"source": pw.get("source", "plant"), "demandMW": pw["totalDemandMW"], "supplyMW": pw["supplyMW"], "marginPct": pw.get("marginPct"),
                        **({"tieIn": pw["tieIn"], "spareMW": pw["spareMW"], "requiredMW": pw["requiredMW"],
                            "powerLines": len([l for l in mp["links"] if l["mode"] == "power"])} if pw.get("source") == "grid" else {})}
    summary["hub"] = mp["meta"].get("hub", "HUB" if any(s_["kind"] == "storage" for s_ in mp["sites"]) else "none")
    summary["external"] = {s_["id"]: s_["external"] for s_ in mp["sites"] if s_.get("external")}
    summary["localNodes"] = {s_["id"]: [{k: n[k] for k in ("id", "item", "purity", "miner", "clock", "rate")} for n in s_["nodes"]]
                             for s_ in mp["sites"] if s_["kind"] == "production" and s_.get("nodes")}
    summary["water"] = {s_["id"]: {k: s_["water"][k] for k in ("extractors", "clock", "perMin", "pipe", "pump", "mainM", "riseM", "confirmed")}
                        | ({"pumps": s_["water"]["pumps"]} if s_["water"].get("pumps", 1) > 1 else {})
                        for s_ in mp["sites"] if s_["kind"] == "production" and s_.get("water")}
    if "--skip-production" in argv:
        summary["skippedProduction"] = [s_["id"] for s_ in mp["sites"] if s_["kind"] == "production"]
    G = ("G1", "G2", "G3", "G4")
    ok = all(g["pass"] for g in summary["gates"].values()) and all(
        all(v[k]["pass"] for k in G if k in v) and "error" not in v for v in summary["sites"].values())
    summary["pass"] = ok
    hb = set()   # hand-placed items of the facilities and of the process blocks (miners, extractors; never in blueprints)
    for s in mp["sites"]:
        lp = os.path.join(out, "production" if s["kind"] == "production" else "facilities", s["id"], "layout.json")
        if (s["kind"] != "production" or (summary["sites"].get(s["id"]) or {}).get("layout") == "block") and os.path.exists(lp):
            hb |= {h["class"] for h in (json.load(open(lp)).get("facility") or {}).get("handPlaced", [])}
    summary["handBuild"] = sorted(hb)
    json.dump(summary, open(os.path.join(out, "base-summary.json"), "w"), indent=1)
    ub_ = summary["unlocks"]
    basis_md = (f"the save's unlocks (session \"{ub_.get('session')}\", tier {ub_['tier']}: {ub_['schematics']} schematics bought, {ub_['mam']} MAM research, "
                f"{ub_['alternates']} alternates; unlocks.json)" if ub_["basis"] == "save" else f"tier {ub_['tier']} (every milestone up to it; MAM: {ub_['mam']})")
    if basis == "save" and planned:
        basis_md = "the save plus planned research (" + ", ".join(planned) + ")"
    md = [f"# {summary['name']}: whole-base run" + ("" if f"tier {tier}" in (summary['name'] or "") else f" (tier {tier})"), "",
          f"Unlock basis: {basis_md}. Belt, lift, pipe, pump and miner tiers are chosen by need within it.", "",
          f"Designer: {summary['designer'] or 'none (hand-build)'}. Highest belt unlocked: {summary['belt'] if isinstance(summary['belt'], str) else (summary['belt'] or {}).get('tier', '-')}; "
          f"belts on the links: {', '.join(summary['linkBelts']) or '-'}. "
          f"All gates: **{'PASS' if ok else 'FAIL'}**.", ""]
    sp_ = summary["power"]
    md += [(f"Power: from the existing grid at the tie-in ({sp_['tieIn'][0]:.0f}, {sp_['tieIn'][1]:.0f}), {sp_['demandMW']} MW demand, "
            f"{sp_['requiredMW']} MW with the margin, of {sp_['spareMW']:g} MW spare (an input; {sp_['powerLines']} power lines)."
            if sp_["source"] == "grid" else f"Power: power plant, {sp_['supplyMW']} MW for {sp_['demandMW']} MW demand.")
           + (" No central storage: targets are delivered at the plants' output docks." if summary["hub"] == "none" else ""), ""]
    for sid, ex in summary["external"].items():
        md.append(f"- {sid} external inputs (input dock, filled from outside the plan): " + ", ".join(
            f"{i} {e['rate']:g}/min" + (f", stock {e['stock']:g} ({e['stockHours']:g} h)" if e.get("stock") else "") + (f" ({e['note']})" if e.get("note") else "")
            for i, e in ex.items()))
    for sid, ns in summary["localNodes"].items():
        md.append(f"- {sid} mines its own nodes: " + ", ".join(f"{n['id']} ({n['item']}, {n['purity']}, Miner {n['miner']} at {n['clock'] * 100:.1f} %, {n['rate']:g}/min)" for n in ns))
    for sid, w in summary["water"].items():
        md.append(f"- {sid} water: {w['extractors']} extractor(s) at {w['clock'] * 100:.1f} %, {w['perMin']:g} m3/min, {w['mainM']:.0f} m {w['pipe']} pipe, "
                  + ((f"{w['pumps']} pumps {w['pump']} in series (rise {w['riseM']:g} m)" if w.get("pumps", 1) > 1 else f"pump {w['pump']}") if w["pump"]
                     else f"no pump (rise {w['riseM']:g} m)") + ("" if w["confirmed"] else "; the water is not confirmed in the game"))
    if summary.get("skippedProduction"):
        md.append(f"- Production plants not laid out in this run (--skip-production): {', '.join(summary['skippedProduction'])}")
    md += ["", "| Site | Kind | Size (m) | Tiles | Machines | Gates | Notes |", "|---|---|---|---|---|---|---|"]
    g0 = summary["gates"]["G0 master plan"]
    md.append(f"| (base) | master plan | | | | G0 {'pass' if g0['pass'] else 'FAIL'} | {'; '.join(g0['failed'])[:120]} |")
    sp = summary["gates"]["G0 site plan"]
    sp_note = "; ".join(sp["failed"] + sp["warnings"])[:160] or f"no overlaps, 16 m roads kept, no node covered ({summary['sitePlanIterations']} pass(es))"
    md.append(f"| (base) | site plan | | | | G0 {'pass' if sp['pass'] else 'FAIL'} | {sp_note} |")
    if "G3 site plan" in summary["gates"]:
        g3s = summary["gates"]["G3 site plan"]
        md.append(f"| (base) | site plan drawing | | | | G3 {'pass' if g3s['pass'] else 'FAIL'} | {'; '.join(g3s['failed'] + g3s['warnings'])[:160]} |")
    for k, v in summary["sites"].items():
        if "error" in v:
            md.append(f"| {k} | {v['kind']} | | | | ERROR | {v['error'][:120]} |"); continue
        gs = " ".join(f"{g} {'pass' if v[g]['pass'] else 'FAIL'}" for g in G if g in v)
        notes = "; ".join(v["G2"]["failed"] + v["G2"]["warnings"])[:160]
        kind = v["kind"] + (" (process block)" if v.get("layout") == "block" else "")
        md.append(f"| {k} | {kind} | {' x '.join(f'{x:g}' for x in v['size'])} | {v['tiles']} | {v['machines']} | {gs} | {notes} |")
    md += ["", "Place by hand (never in blueprints): " + (", ".join(summary["handBuild"]) or "nothing"), ""]
    open(os.path.join(out, "base-summary.md"), "w").write("\n".join(md))
    # project plan: work packages, materials, stages (and the save's stock); then the 3D map
    pjf = os.path.join(out, "project.json")
    if os.path.exists(pjf):
        os.remove(pjf)   # a stale project from an earlier run must not stand in for a failed one
    r = subprocess.run(["node", P("project.mjs"), out] + (["--save", save] if save else []) + (["--terrain", terrain] if terrain else []), capture_output=True, text=True)
    log.write(f"$ node project.mjs\n{r.stdout[-2000:]}{r.stderr[-2000:]}\n")
    # the project plan and the viewer plan are outputs too: a failure there fails the run (it used to pass silently)
    steps = {"project": {"pass": r.returncode == 0 and os.path.exists(pjf)}}
    if not steps["project"]["pass"]:
        steps["project"]["error"] = log.scrub(f"project.mjs failed: {(r.stderr or r.stdout)[-300:]}")
    viewer = opt(argv, "--viewer", None)
    if viewer and r.returncode == 0:
        r2 = subprocess.run(["node", os.path.join(HERE, "..", "viewer", "plans.mjs"), out, viewer], capture_output=True, text=True)
        log.write(f"$ node plans.mjs\n{r2.stdout[-2000:]}{r2.stderr[-2000:]}\n")
        steps["viewer"] = {"pass": r2.returncode == 0}
        if r2.returncode != 0:
            steps["viewer"]["error"] = log.scrub(f"plans.mjs failed: {(r2.stderr or r2.stdout)[-300:]}")
    summary["outputs"] = steps
    if not all(v["pass"] for v in steps.values()):
        ok = summary["pass"] = False
        md.append("**Outputs failed:** " + "; ".join(v["error"] for v in steps.values() if not v["pass"]))
        open(os.path.join(out, "base-summary.md"), "w").write("\n".join(md))
    json.dump(summary, open(os.path.join(out, "base-summary.json"), "w"), indent=1)
    print(json.dumps({"pass": ok, "G0": g0["pass"], "sites": {k: ("ERROR" if "error" in v else all(v[g]["pass"] for g in G if g in v))
                                                               for k, v in summary["sites"].items()},
                      **({"outputs": {k: v["pass"] for k, v in steps.items()}} if not all(v["pass"] for v in steps.values()) else {})}))


if __name__ == "__main__":
    main(sys.argv)
