"""Check the P1 aluminium works (docs/15, block 1) as the planner makes it, against the hand design.
Usage: python3 -I studies/check-p1.py --plan <plan.json>      the solver plan (WP2)
       python3 -I studies/check-p1.py <base-run-dir> [--require layout,blueprints,project]
                                                               a base.py run of requirements/p1-alu.json: the plan section
                                                               (plans/F-P1.json), the master plan section (WP3) and the
                                                               layout section (the process block, WP4), the blueprints and
                                                               the project sections (WP5)
Plan section, from docs/15 (tolerances: clocks 0.002, raw 0.5/min):
  steps by recipe (machines, clock): Alumina Solution (1, 1.0), Aluminum Scrap (1, 0.5), Silica (3, 0.889),
  Aluminum Ingot (2, 1.0), Alclad Aluminum Sheet (1, 1.0), Aluminum Casing (1, 1.0), and no other step;
  raw Bauxite 120, Water 120, Coal 60, Raw Quartz 60 and nothing else; external Copper Ingot 10;
  the Alumina Solution step sends its by-product Silica 50 to the Aluminum Ingot step; the Aluminum Scrap step sends its
  by-product Water 60 to the Alumina Solution step; products Alclad Aluminum Sheet 30 and Aluminum Casing 60, nothing
  exported or left over; totals.powerMW between 100 and 110.
Master plan section (masterplan.json):
  - no site of kind storage or power (no hub, grid power);
  - F-P1 delivers Alclad Aluminum Sheet 30 and Aluminum Casing 60 at its output dock, with overflow Aluminum Ingot and the
    external input Copper Ingot 10/min (stock 300);
  - its own node BP_ResourceNode633 has a Mk2 miner at clock 1.0, 120/min;
  - F-P1 water: 1 extractor, 120 m3/min, Mk1 pipe, and a pump only when the rise from water.at is over 10 m;
  - exactly two outposts, at the pinned nodes: coal ..._1807610722 Mk2 at clock 1.0, 60/min; quartz ..._1645035472 Mk2
    at clock 0.25, 60/min;
  - the coal and quartz links are one Mk3 belt each (60 x growth 3 = 180);
  - no link carries Water;
  - power source grid: demand 140-180 MW and 1.15 x demand <= 300 MW;
  - a power-line link starts at the line end (1036, 518);
  - BP_ResourceNode634 is not used.
Layout section (production/F-P1/layout.json, the process block; WP4), checked from the layout's own geometry:
  - machines by recipe (class, count, clock): Refinery 1 x Recipe_AluminaSolution_C 1.0 and 1 x Recipe_AluminumScrap_C 0.5,
    Constructor 3 x Recipe_Silica_C 0.889, Foundry 2 x Recipe_IngotAluminum_C 1.0, Assembler 1 x Recipe_AluminumSheet_C
    1.0, Constructor 1 x Recipe_AluminumCasing_C 1.0, and no other process machine; every recipePath is the one in
    recipe-paths.json;
  - a hand-placed Build_MinerMk2_C within 3 m (world) of node (1060.5, 504.8) and a hand-placed Build_WaterPump_C within
    10 m of the master plan's water.at, both at clock 1.0;
  - every pipe Mk1 and at most 300 m3/min; pumps, if any, Build_PipelinePump_C; belts and lifts Mk4 or lower;
  - water loop: a pipe path joins the scrap refinery's PipeOutputFactory to the alumina refinery's PipeInputFactory, and
    the fresh water (from the extractor) joins that path on the header after the recycle has entered it;
  - silica loop: following the belts (and lifts) downstream, the alumina refinery's Output1 reaches the foundries' silica
    lane first and the constructors' silica merges into it further down, before the first foundry takes its silica;
  - docks: the input dock holds Copper Ingot; the output dock stores Alclad Aluminum Sheet, Aluminum Casing and the
    Aluminum Ingot overflow (an overflow splitter on the ingot lane whose overflow reaches that storage);
  - facility.power.consumedMW 125-150; the slab is at most 6 Mk2 40 m tiles (the hand design: 3); gates.json has no G2
    pipe crossing or clearance failure.
Blueprints section (WP5: the tile-bp summaries and the .sbp files of F-P1, both outposts and the library, read back with
studies/bp-dump.mjs, parse only):
  - no blocking problem in the tile-bp summary of F-P1 and of each outpost;
  - every machine with a recipe carries the recipe path of recipe-paths.json; each refinery runs at clock 1.0 or 0.5;
  - every building class in every blueprint is unlocked in the save, checked without techlevel.py: some schematic of the
    game data that unlocks the class is a tutorial or is listed in the run's unlocks.json (the save's purchases: milestones,
    MAM, the AWESOME shop and its customizer groups). Classes that no schematic unlocks (parts of another building) are
    skipped; so are entities that are not buildings.
Project section (WP5, project.json):
  - at least 3 stages; the power-line package from the grid tie-in (1036, 518) is in the first stage, the outposts come
    before the stage with the input-container fill, and that fill is 300 Copper Ingot;
  - a stock check against the save (every stage has one) whose shortages are only among Concrete, Iron Rod, Cable, Rotor,
    Reinforced Iron Plate, Computer and Modular Frame (docs/15: they sit in the machine buffers);
  - total power demand within 10 % of the hand design's 160 MW.
Prints 'check-p1 <section>: ok' or the failures (exit 1). A section the run does not have yet is reported as skipped
(exit 0) unless it is named in --require.
"""
import json, math, os, sys

STEPS = {"Alumina Solution": (1, 1.0), "Aluminum Scrap": (1, 0.5), "Silica": (3, 0.889), "Aluminum Ingot": (2, 1.0),
         "Alclad Aluminum Sheet": (1, 1.0), "Aluminum Casing": (1, 1.0)}
RAW = {"Bauxite": 120, "Water": 120, "Coal": 60, "Raw Quartz": 60}
EXTERNAL = {"Copper Ingot": 10}
PRODUCTS = {"Alclad Aluminum Sheet": 30, "Aluminum Casing": 60}
LOOPS = [("Alumina Solution", "Silica", 50, "Aluminum Ingot"), ("Aluminum Scrap", "Water", 60, "Alumina Solution")]


def check_plan(p):
    bad = []
    by_recipe = {s["recipe"]: s for s in p["steps"]}
    for r, (n, c) in STEPS.items():
        s = by_recipe.get(r)
        if not s:
            bad.append(f"no {r} step")
        elif s["machines"] != n or abs(s["clock"] - c) > 0.002:
            bad.append(f"{r}: {s['machines']} x {s['clock']:.4f}, want {n} x {c}")
    extra = sorted(set(by_recipe) - set(STEPS))
    if extra:
        bad.append("extra steps: " + ", ".join(extra))
    raw = {r["item"]: r["perMin"] for r in p.get("raw", [])}
    for k, v in RAW.items():
        if abs(raw.get(k, 0.0) - v) > 0.5:
            bad.append(f"raw {k} {raw.get(k, 0.0)}, want {v}")
    if set(raw) - set(RAW):
        bad.append("extra raw: " + ", ".join(sorted(set(raw) - set(RAW))))
    ext = {e["item"]: e["perMin"] for e in p.get("external", [])}
    if set(ext) != set(EXTERNAL) or any(abs(ext[k] - v) > 0.01 for k, v in EXTERNAL.items() if k in ext):
        bad.append(f"external {ext}, want {EXTERNAL}")
    steps = {s["item"]: s for s in p["steps"]}
    for frm, item, rate, to in LOOPS:
        s = next((s for s in p["steps"] if s["recipe"] == frm), None)
        bp = next((b for b in (s or {}).get("byproducts", []) if b["item"] == item), None)
        if not bp:
            bad.append(f"{frm}: no by-product {item}"); continue
        if abs(bp["perMin"] - rate) > 0.01:
            bad.append(f"{frm}: by-product {item} {bp['perMin']}, want {rate}")
        dest = [t for t in bp.get("to", []) if t.get("kind") == "step" and t["to"] in steps and steps[t["to"]]["recipe"] == to]
        if abs(sum(t["perMin"] for t in dest) - rate) > 0.01:
            bad.append(f"{frm}: by-product {item} goes to {bp.get('to')}, want {rate}/min to the {to} step")
    prods = {x["item"]: x["perMin"] for x in p.get("products", [])}
    if set(prods) != set(PRODUCTS) or any(abs(prods[k] - v) > 0.01 for k, v in PRODUCTS.items() if k in prods):
        bad.append(f"products {prods}, want {PRODUCTS}")
    if p.get("exports"):
        bad.append("exports " + ", ".join(f"{e['item']} {e['perMin']} to {e['to']}" for e in p["exports"]))
    if p.get("surplus"):
        bad.append(f"surplus {p['surplus']}")
    mw = p.get("totals", {}).get("powerMW", 0)
    if not 100 <= mw <= 110:
        bad.append(f"power {mw} MW, want 100-110")
    return bad


COAL = "BP_ResourceNode573_UAID_40B076DF2F797DE001_1807610722"
QUARTZ = "BP_ResourceNode474_UAID_40B076DF2F798DDF01_1645035472"
BAUXITE = "BP_ResourceNode633"
SPARE_BAUXITE = "BP_ResourceNode634"
TIE_IN = (1036.0, 518.0)


def check_masterplan(mp):
    bad = []
    kinds = sorted({s["kind"] for s in mp["sites"]} & {"storage", "power"})
    if kinds:
        bad.append("sites of kind " + ", ".join(kinds))
    f = next((s for s in mp["sites"] if s["id"] == "F-P1"), None)
    if not f:
        return bad + ["no F-P1 site"]
    dl = f.get("delivers") or {}
    for i, r in PRODUCTS.items():
        if abs(dl.get(i, 0.0) - r) > 0.01:
            bad.append(f"F-P1 delivers {i} {dl.get(i, 0.0)}, want {r}")
    if "Aluminum Ingot" not in (f.get("overflow") or []):
        bad.append(f"F-P1 overflow {f.get('overflow')}, want Aluminum Ingot")
    ex = (f.get("external") or {}).get("Copper Ingot") or {}
    if ex.get("supply") != "external" or abs(ex.get("rate", 0) - 10) > 0.01 or ex.get("stock") != 300:
        bad.append(f"F-P1 external Copper Ingot {ex}, want 10/min, stock 300")
    loc = {n["id"]: n for n in f.get("nodes", []) if n.get("local")}
    n = loc.get(BAUXITE)
    if not n:
        bad.append(f"F-P1 does not mine its own node {BAUXITE}")
    elif n["miner"] != "Mk2" or abs(n["clock"] - 1.0) > 1e-3 or abs(n["rate"] - 120) > 0.01:
        bad.append(f"{BAUXITE}: Miner {n['miner']} at {n['clock']}, {n['rate']}/min, want Mk2 at 1.0, 120/min")
    w = f.get("water") or {}
    if w.get("extractors") != 1 or abs(w.get("perMin", 0) - 120) > 0.01 or w.get("pipe") != "Mk1":
        bad.append(f"F-P1 water {w.get('extractors')} extractor(s), {w.get('perMin')} m3/min, pipe {w.get('pipe')}, want 1, 120, Mk1")
    if (w.get("riseM", 0) > 10.0) != bool(w.get("pump")):
        bad.append(f"F-P1 water: rise {w.get('riseM')} m with pump {w.get('pump')} (a pump only over 10 m)")
    outposts = [s for s in mp["sites"] if s["kind"] == "outpost"]
    want = {COAL: ("Coal", 1.0, 60), QUARTZ: ("Raw Quartz", 0.25, 60)}
    got = {nd["id"]: (s, nd) for s in outposts for nd in s.get("nodes", [])}
    if len(outposts) != 2 or set(got) != set(want):
        bad.append(f"outposts {[s['id'] for s in outposts]} on nodes {sorted(got)}, want two outposts on the pinned coal and quartz nodes")
    for nid, (item, clk, rate) in want.items():
        if nid not in got:
            continue
        s, nd = got[nid]
        if nd["item"] != item or nd["miner"] != "Mk2" or abs(nd["clock"] - clk) > 1e-3 or abs(nd["rate"] - rate) > 0.01:
            bad.append(f"{nid[:19]}...: {nd['item']} Miner {nd['miner']} at {nd['clock']}, {nd['rate']}/min, want {item} Mk2 at {clk}, {rate}/min")
        lk = [l for l in mp["links"] if l["from"] == s["id"] and l["mode"] != "power"]
        belts = [b for l in lk for b in l.get("belts", [])]
        if len(lk) != 1 or lk[0]["mode"] != "belt" or lk[0]["to"] != "F-P1" or len(belts) != 1 or belts[0]["tier"] != "Mk3" or belts[0]["count"] != 1:
            bad.append(f"{item} link {[(l['id'], l['mode'], l['to'], l.get('tier')) for l in lk]}, want one Mk3 belt to F-P1")
        elif abs(belts[0].get("sizedFor", 0) - 180) > 0.01:
            bad.append(f"{item} link sized for {belts[0].get('sizedFor')}, want 180 (60 x growth 3)")
    for l in mp["links"]:
        if any(i["item"] == "Water" for i in l.get("items", [])):
            bad.append(f"{l['id']} carries Water")
    pw = mp.get("power") or {}
    if pw.get("source") != "grid":
        bad.append(f"power source {pw.get('source')}, want grid")
    else:
        d = pw["totalDemandMW"]
        if not 140 <= d <= 180:
            bad.append(f"power demand {d} MW, want 140-180")
        if 1.15 * d > 300 + 1e-6:
            bad.append(f"1.15 x {d} MW is above 300 MW")
    starts = [l for l in mp["links"] if l["mode"] == "power" and math.dist((l.get("fromAt") or l.get("points", [[1e9, 1e9]])[0])[:2], TIE_IN) < 1.0]
    if not starts:
        bad.append("no power-line link starts at (1036, 518)")
    if any(nd["id"] == SPARE_BAUXITE for s in mp["sites"] for nd in s.get("nodes", [])):
        bad.append(f"{SPARE_BAUXITE} is used (kept for blocks 2 and 3)")
    return bad


STEP_CLASS = {"Recipe_AluminaSolution_C": ("Build_OilRefinery_C", 1, 1.0), "Recipe_AluminumScrap_C": ("Build_OilRefinery_C", 1, 0.5),
              "Recipe_Silica_C": ("Build_ConstructorMk1_C", 3, 0.889), "Recipe_IngotAluminum_C": ("Build_FoundryMk1_C", 2, 1.0),
              "Recipe_AluminumSheet_C": ("Build_AssemblerMk1_C", 1, 1.0), "Recipe_AluminumCasing_C": ("Build_ConstructorMk1_C", 1, 1.0)}
NODE_AT = (1060.5, 504.8)
HERE = os.path.dirname(os.path.abspath(__file__))


def _k(p):
    return tuple(round(v, 2) for v in p)


def _on_seg(pt, a, b, tol=0.05):
    ab = [b[i] - a[i] for i in range(3)]
    l2 = sum(v * v for v in ab)
    if l2 < 1e-12:
        return None
    t = sum((pt[i] - a[i]) * ab[i] for i in range(3)) / l2
    if t < -1e-6 or t > 1 + 1e-6:
        return None
    return t if math.dist(pt, [a[i] + t * ab[i] for i in range(3)]) < tol else None


def graph(polylines, extra_pts, directed):
    """Adjacency over points: every polyline split at every key point (polyline ends, nodes) lying on it."""
    keys = [tuple(p) for pl in polylines for p in (pl[0], pl[-1])] + [tuple(p) for p in extra_pts]
    adj = {}
    for pl in polylines:
        seq = []
        for a, b in zip(pl, pl[1:]):
            on = sorted({(t, _k(q)) for q in keys for t in [_on_seg(q, a, b)] if t is not None})
            seq += [_k(a)] + [q for _, q in on] + [_k(b)]
        clean = [seq[0]] + [q for i, q in enumerate(seq[1:], 1) if q != seq[i - 1]]
        for u, v in zip(clean, clean[1:]):
            adj.setdefault(u, set()).add(v)
            if not directed:
                adj.setdefault(v, set()).add(u)
    return adj


def path(adj, start, goals):
    from collections import deque
    start = _k(start)
    goals = {_k(g) for g in goals}
    prev, dq = {start: None}, deque([start])
    while dq:
        u = dq.popleft()
        if u in goals:
            out = []
            while u is not None:
                out.append(u); u = prev[u]
            return out[::-1]
        for v in adj.get(u, ()):
            if v not in prev:
                prev[v] = u; dq.append(v)
    return None


def last_run(pts):
    """Index of the first point of the last straight horizontal run of a path before its final drop/bend to the port."""
    i = len(pts) - 1
    while i > 0 and not (abs(pts[i][2] - pts[i - 1][2]) < 1e-6 and abs(pts[i][1] - pts[i - 1][1]) < 1e-6 and abs(pts[i][0] - pts[i - 1][0]) > 1e-6):
        i -= 1
    j = i
    while j > 0 and abs(pts[j][1] - pts[j - 1][1]) < 1e-6 and abs(pts[j][2] - pts[j - 1][2]) < 1e-6 and abs(pts[j][0] - pts[j - 1][0]) > 1e-6:
        j -= 1
    return j, i


def check_layout(lay, mp, gates):
    bad = []
    f = lay["floors"][0]
    ms = f["machines"]
    rp = json.load(open(os.path.join(HERE, "..", "recipe-paths.json")))
    proc = [m for m in ms if m.get("recipe")]
    for r, (cls, n, clk) in STEP_CLASS.items():
        got = [m for m in proc if m["recipe"] == r]
        if len(got) != n or any(m["class"] != cls or abs(m["clock"] - clk) > 0.002 for m in got):
            bad.append(f"{r}: {[(m['class'], m['clock']) for m in got]}, want {n} x {cls} at {clk}")
    extra = sorted({m["recipe"] for m in proc} - set(STEP_CLASS))
    if extra:
        bad.append("other process machines: " + ", ".join(extra))
    for m in proc:
        if m.get("recipePath") != rp.get(m["recipe"]):
            bad.append(f"{m['tag']} recipePath {m.get('recipePath')} is not recipe-paths.json's {rp.get(m['recipe'])}")
    o = lay["meta"]["facility"]["origin"]
    world = lambda m: (o["worldX"] + m["x"], o["worldY"] - m["y"])
    site = next((s for s in mp["sites"] if s["id"] == "F-P1"), {})
    wat = (site.get("water") or {}).get("at")
    for cls, at, tol in (("Build_MinerMk2_C", NODE_AT, 3.0), ("Build_WaterPump_C", tuple(wat[:2]) if wat else None, 10.0)):
        got = [m for m in ms if m["class"] == cls]
        if not got or at is None:
            bad.append(f"no {cls}" + ("" if at else " (no water.at in the master plan)")); continue
        for m in got:
            d = math.dist(world(m), at)
            if not m.get("handPlaced") or d > tol or abs(m.get("clock", 0) - 1.0) > 1e-3:
                bad.append(f"{m['tag']} {cls}: hand-placed {m.get('handPlaced')}, {d:.1f} m from ({at[0]:g}, {at[1]:g}), clock {m.get('clock')} "
                           f"(want hand-placed, within {tol:g} m, clock 1.0)")
    for p in f["pipes"]:
        if p["tier"] != "Mk1" or p["rate"] > 300 + 1e-6:
            bad.append(f"pipe {p['id']} {p['tier']} {p['rate']} m3/min (want Mk1, <= 300)")
    for n in f["fluidNodes"]:
        if n["kind"] == "pump" and n["class"] != "Build_PipelinePump_C":
            bad.append(f"pump {n['class']} (want Build_PipelinePump_C)")
    rank = lambda t: int(str(t)[2:]) if str(t).startswith("Mk") else 99
    for b in f["belts"]:
        if rank(b["tier"]) > 4:
            bad.append(f"belt {b['id']} {b['tier']} (want Mk4 or lower)")
    for lf in f["lifts"]:
        if rank(lf["tier"]) > 4:
            bad.append(f"lift at ({lf['x']}, {lf['y']}) {lf['tier']} (want Mk4 or lower)")
    # water loop (pipes: undirected)
    rf = {m["recipe"]: m for m in proc if m["class"] == "Build_OilRefinery_C"}
    alu, scr = rf.get("Recipe_AluminaSolution_C"), rf.get("Recipe_AluminumScrap_C")
    face = lambda q: (q["face"][0], q["face"][1], q["z"])
    if alu and scr:
        pa = graph([p["points"] for p in f["pipes"]], [(n["x"], n["y"], n["z"]) for n in f["fluidNodes"]], False)
        pin = [face(q) for q in alu["pipeIn"] if q.get("conn") == "PipeInputFactory"]
        pout = [face(q) for q in scr["pipeOut"] if q.get("conn") == "PipeOutputFactory"]
        P = path(pa, pout[0], pin) if pin and pout else None
        wx = [m for m in ms if m["class"] == "Build_WaterPump_C"]
        Q = path(pa, face(wx[0]["pipeOut"][0]), pin) if wx and pin else None
        if not P:
            bad.append("water loop: no pipe path from the scrap refinery's PipeOutputFactory to the alumina refinery's PipeInputFactory")
        elif not Q:
            bad.append("water loop: no pipe path from the water extractor to the alumina refinery")
        else:
            J = next((i for i, q in enumerate(P) if q in set(Q)), None)
            h0, h1 = last_run(P)
            if J is None or not (h0 < J <= h1):
                bad.append(f"water loop: the fresh water joins the recycle path at {P[J] if J is not None else None}, not on the header after the recycle "
                           f"(header {P[h0]}..{P[h1]})")
    else:
        bad.append("water loop: alumina or scrap refinery missing")
    # silica loop (belts and lifts: directed)
    pls = [b["points"] for b in f["belts"]]
    for lf in f["lifts"]:
        lo, hi = (lf["x"], lf["y"], min(lf["z0"], lf["z1"])), (lf["x"], lf["y"], max(lf["z0"], lf["z1"]))
        pls.append([lo, hi] if lf["kind"] == "rise" else [hi, lo])
    ba = graph(pls, [(n["x"], n["y"], n["z"]) for n in f["nodes"]], True)
    fys = [m for m in proc if m["recipe"] == "Recipe_IngotAluminum_C"]
    cns = [m for m in proc if m["recipe"] == "Recipe_Silica_C"]
    lift_of = lambda m, role, k: next(((lf["x"], lf["y"], min(lf["z0"], lf["z1"])) for lf in f["lifts"] if lf["machine"] == m["tag"] and lf["port"] == k
                                       and lf["kind"] == ("rise" if role == "out" else "drop")), None)
    if alu and fys and cns:
        k1 = next((k for k, q in enumerate(alu["out"]) if q.get("conn") == "Output1"), None)
        fy_si = [lift_of(m, "in", k) for m in fys for k, io in enumerate((m.get("io") or {}).get("in", [])) if io["item"] == "Silica"]
        fy_si = [q for q in fy_si if q]
        S = path(ba, lift_of(alu, "out", k1), fy_si) if k1 is not None and lift_of(alu, "out", k1) else None
        C = path(ba, lift_of(cns[0], "out", 0), fy_si) if lift_of(cns[0], "out", 0) else None
        if not S:
            bad.append("silica loop: the alumina refinery's Output1 does not reach a foundry's silica input")
        elif not C:
            bad.append("silica loop: the constructors' silica does not reach a foundry")
        else:
            M = next((i for i, q in enumerate(S) if q in set(C)), None)
            h0, h1 = last_run(S)
            if M is None or not (h0 < M <= h1):
                bad.append(f"silica loop: the constructors' silica merges at {S[M] if M is not None else None}, not on the foundry lane after the by-product "
                           f"(lane {S[h0]}..{S[h1]})")
    else:
        bad.append("silica loop: machines missing")
    # docks
    fac = lay["facility"]
    ind = {s["item"] for s in fac.get("storage", []) if s.get("dock") == "input"}
    outd = {s["item"]: s for s in fac.get("storage", []) if s.get("dock") == "output"}
    if "Copper Ingot" not in ind:
        bad.append(f"input dock holds {sorted(ind)}, want Copper Ingot")
    for it in ("Alclad Aluminum Sheet", "Aluminum Casing", "Aluminum Ingot"):
        if it not in outd:
            bad.append(f"output dock has no storage for {it}")
    if "Aluminum Ingot" in outd:
        st = [m for m in ms if m.get("blockDock") == "out" and m.get("item") == "Aluminum Ingot"]
        ov = [n for n in f["nodes"] if n["kind"] == "splitter" and n.get("rule") == "overflow"]
        tgt = [lift_of(m, "in", 0) for m in st]
        if outd["Aluminum Ingot"].get("kind") != "overflow" or not ov or not any(path(ba, (n["x"], n["y"], n["z"]), [t for t in tgt if t]) for n in ov):
            bad.append("output dock: no overflow splitter whose overflow reaches the Aluminum Ingot storage")
    mw = fac["power"]["consumedMW"]
    if not 125 <= mw <= 150:
        bad.append(f"power {mw} MW, want 125-150")
    t = lay["stats"]["tiles"]
    if t.get("designer") != "Mk2" or t.get("sizeM") != 40 or t["count"] > 6:
        bad.append(f"slab {t['count']} x {t.get('designer')} {t.get('sizeM')} m tiles, want at most 6 Mk2 40 m tiles (hand design: 3)")
    g2 = (gates or {}).get("G2 facility") or {}
    pf = [c["name"] for c in g2.get("checks", []) if not c["pass"] and c.get("hard", True) and "pipe" in c["name"] and ("cross" in c["name"] or "apart" in c["name"])]
    if not gates:
        bad.append("no gates.json")
    elif pf:
        bad.append("G2 pipe crossing/clearance: " + "; ".join(pf[:4]))
    return bad, f"{len(proc)} process machines, {t['count']} x {t.get('sizeM')} m tiles (hand design 3), {mw} MW"


SHORT_OK = {"Concrete", "Iron Rod", "Cable", "Rotor", "Reinforced Iron Plate", "Computer", "Modular Frame"}
HERE = os.path.dirname(os.path.abspath(__file__))


def save_unlocked(run):
    """(class -> unlocked?) for every building class some schematic unlocks, from the game data and the run's unlocks.json
    alone: unlocked when a schematic that unlocks it is a tutorial or bought in the save."""
    gdp = os.environ.get("SF_GAME_DATA") or os.path.join(HERE, "../../../references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json")
    gd = json.load(open(gdp))["gameData"]
    have = set(json.load(open(os.path.join(run, "unlocks.json")))["schematics"])
    S = gd["schematics"].values() if isinstance(gd["schematics"], dict) else gd["schematics"]
    out = {}
    for x in S:
        for b in x.get("unlocksBuildings", []):
            c = "Build_" + b.removeprefix("Build_").removesuffix("_C") + "_C"
            out[c] = out.get(c, False) or x["type"] == "tutorial" or x["className"] in have
    return out


def check_blueprints(run, mp):
    import subprocess
    bad, n_files, n_ref = [], 0, 0
    if not os.path.exists(os.path.join(run, "unlocks.json")):
        return [f"no unlocks.json in {os.path.basename(os.path.abspath(run))}: the run is not on the save's unlocks"], ""
    ok_cls = save_unlocked(run)
    seen = set()
    paths = json.load(open(os.path.join(HERE, "..", "recipe-paths.json")))
    sites = [("production", "F-P1")] + [("facilities", s["id"]) for s in mp["sites"] if s["kind"] == "outpost"]
    dirs = []
    for kind, sid in sites:
        d = os.path.join(run, kind, sid, "bp")
        sf = os.path.join(d, "tile-bp-summary.json")
        if not os.path.exists(sf):
            bad.append(f"{sid}: no bp/tile-bp-summary.json"); continue
        b = json.load(open(sf)).get("blocking", {})
        if b.get("count"):
            bad.append(f"{sid}: {b['count']} blocking problem(s): " + "; ".join(f"{x['code']}: {x.get('msg', x.get('message', ''))}"[:160] for x in b.get("problems", [])[:3]))
        dirs.append(d)
    if os.path.isdir(os.path.join(run, "library")):
        dirs.append(os.path.join(run, "library"))
    r = subprocess.run(["node", os.path.join(HERE, "bp-dump.mjs"), *dirs], capture_output=True, text=True)
    if r.returncode != 0:
        return bad + [f"bp-dump.mjs failed: {(r.stderr or r.stdout)[-200:]}"], ""
    dump = json.loads(r.stdout.strip().splitlines()[-1])["files"]
    for f, v in dump.items():
        n_files += 1
        seen |= set(v["classes"])
        lk = sorted(c for c in v["classes"] if ok_cls.get(c) is False)
        if lk:
            bad.append(f"{f}: holds {', '.join(lk)} (not unlocked in the save)")
        for m in v["machines"]:
            rc = m["recipe"].rsplit(".", 1)[-1]
            if paths.get(rc) != m["recipe"]:
                bad.append(f"{f}: {m['class']} recipe path {m['recipe']} is not the one in recipe-paths.json ({paths.get(rc)})")
            if m["class"] == "Build_OilRefinery_C":
                n_ref += 1
                if not any(abs(m["clock"] - c) < 1e-4 for c in (1.0, 0.5)):
                    bad.append(f"{f}: refinery {rc} at clock {m['clock']} (1.0 or 0.5 expected)")
    if not n_ref:
        bad.append("no refinery in any blueprint")
    checked = sorted(c for c in seen if c in ok_cls)
    return bad, f"{n_files} blueprint files, {n_ref} refinery entities, {len(checked)} building classes all unlocked in the save"


def check_project(pj):
    bad, st = [], pj.get("stages", [])
    if len(st) < 3:
        bad.append(f"{len(st)} stages (at least 3 expected)")
    pk = {p["id"]: p for p in pj["packages"]}
    stage_i = {s["id"]: i for i, s in enumerate(st)}
    where = {}
    for i, s in enumerate(st):
        for u in s["packages"]:
            where.setdefault(u.split(".")[0] if u.split(".")[0] in pk and pk[u.split(".")[0]].get("parts") else u, []).append(i)
    tie = [p for p in pj["packages"] if p["kind"] == "link" and p["type"] == "power" and p.get("ends")
           and math.hypot(p["ends"][0][0] - 1036, p["ends"][0][1] - 518) <= 2]
    if not tie:
        bad.append("no power-line package starts at the tie-in (1036, 518)")
    elif min(where.get(tie[0]["id"], [99])) != 0:
        bad.append(f"the tie-in power line {tie[0]['id']} is not in the first stage")
    fills = [(i, t) for i, s in enumerate(st) for t in s.get("tasks", []) if t.get("kind") == "fill"]
    if not any(t["item"] == "Copper Ingot" and t["amount"] == 300 for _, t in fills):
        bad.append("no task to fill 300 Copper Ingot into the input container")
    outs = [min(where.get(p["id"], [99])) for p in pj["packages"] if p["kind"] == "site" and p["type"] == "outpost"]
    if fills and outs and max(outs) >= min(i for i, _ in fills):
        bad.append("the outposts are not built before the input container is filled")
    if not pj["meta"].get("save"):
        bad.append("no stock check against a save (run with --save)")
    else:
        if any("stock" not in s for s in st):
            bad.append("a stage has no stock check")
        short = sorted({i for s in st for i in s.get("stock", {}).get("short", {})} - SHORT_OK)
        if short:
            bad.append("short beyond the machine-buffer items of docs/15: " + ", ".join(short))
    mw = pj["summary"]["power"].get("totalDemandMW", 0)
    if abs(mw - 160) > 16:
        bad.append(f"power demand {mw} MW is not within 10 % of 160 MW")
    last = st[-1] if st else {}
    return bad, (f"{len(st)} stages, {mw} MW, short at the end: " + (", ".join(f"{k} {v}" for k, v in last.get("stock", {}).get("short", {}).items()) or "none"))


def main(argv):
    if len(argv) >= 3 and argv[1] == "--plan":
        bad = check_plan(json.load(open(argv[2])))
        print("check-p1 plan: " + ("ok" if not bad else "FAIL: " + "; ".join(bad)))
        sys.exit(1 if bad else 0)
    if len(argv) >= 2 and os.path.isdir(argv[1]):
        run = argv[1]
        req = set(argv[argv.index("--require") + 1].split(",")) if "--require" in argv else set()
        fail = False
        pf = os.path.join(run, "plans", "F-P1.json")
        if not os.path.exists(pf):
            print(f"check-p1 plan: FAIL: no plans/F-P1.json in {os.path.basename(os.path.abspath(run))} (the master plan did not finish)"); sys.exit(1)
        bad = check_plan(json.load(open(pf)))
        print("check-p1 plan: " + ("ok" if not bad else "FAIL: " + "; ".join(bad)))
        fail |= bool(bad)
        mf = os.path.join(run, "masterplan.json")
        if not os.path.exists(mf):
            print("check-p1 masterplan: FAIL: no masterplan.json"); sys.exit(1)
        bad = check_masterplan(json.load(open(mf)))
        print("check-p1 masterplan: " + ("ok" if not bad else "FAIL: " + "; ".join(bad)))
        fail |= bool(bad)
        if "block" in req:
            req.add("layout")
        lf = os.path.join(run, "production", "F-P1", "layout.json")
        if not os.path.exists(lf):
            print("check-p1 layout: " + ("FAIL" if "layout" in req else "skipped") + ": no production/F-P1/layout.json in this run")
            fail |= "layout" in req
        else:
            gf = os.path.join(run, "production", "F-P1", "gates.json")
            bad, info = check_layout(json.load(open(lf)), json.load(open(mf)), json.load(open(gf)) if os.path.exists(gf) else None)
            print("check-p1 layout: " + (f"ok ({info})" if not bad else "FAIL: " + "; ".join(bad)))
            fail |= bool(bad)
        if "outputs" in req:
            req |= {"blueprints", "project"}
        if not os.path.exists(os.path.join(run, "production", "F-P1", "bp", "tile-bp-summary.json")):
            print("check-p1 blueprints: " + ("FAIL" if "blueprints" in req else "skipped") + ": no production/F-P1/bp in this run (base.py --blueprints)")
            fail |= "blueprints" in req
        else:
            bad, info = check_blueprints(run, json.load(open(mf)))
            print("check-p1 blueprints: " + (f"ok ({info})" if not bad else "FAIL: " + "; ".join(bad)))
            fail |= bool(bad)
        pjf = os.path.join(run, "project.json")
        if not os.path.exists(pjf):
            print("check-p1 project: " + ("FAIL" if "project" in req else "skipped") + ": no project.json in this run")
            fail |= "project" in req
        else:
            bad, info = check_project(json.load(open(pjf)))
            print("check-p1 project: " + (f"ok ({info})" if not bad else "FAIL: " + "; ".join(bad)))
            fail |= bool(bad)
        sys.exit(1 if fail else 0)
    print(__doc__); sys.exit(2)


if __name__ == "__main__":
    main(sys.argv)
