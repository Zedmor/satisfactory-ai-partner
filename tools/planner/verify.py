"""Verification gates for the industrial planning pipeline.
Usage: python3 -I verify.py <plan.json> <layout.json> <gates.json> [--cad cad-summary.json] [--bp tile-bp-summary.json]
       python3 -I verify.py --plan <plan.json> <gates.json>          (G1 only: a solver plan before any layout)
       python3 -I verify.py --facility <sf-game-data.json> <layout.json> <gates.json> [--plan <plan.json>] [--cad ...] [--bp ...]
                     (--plan: a process block's solver plan; G1 runs on it and G2 facility compares the block with it)
       python3 -I verify.py --masterplan <masterplan.json> <gates.json> [--cad site-cad-summary.json]

G0 master plan  targets, node caps, power margin, link utilisation, modes and tiers unlocked (computed by masterplan.py);
                verify.py re-checks every link, miner, pipe and pump tier against the unlock basis (meta.unlocks: the tier, or
                the save), the grid's spare capacity (grid power), every target delivered at a dock (the hub, or the output
                dock of its factory), external inputs declared, and no fluid on a belt, truck, drone or freight wagon

G1 plan     mass balance, clocks, machine counts. Schema 2 plans (solve.py v2): every product and by-product, the
            delivered products, the exports (dock, sink, store) and the external inputs balance per item; each input's
            sources and each product's destinations sum to its rate; every by-product goes to a step of the plan or to the
            outlet its policy allows (fluids: a step or the dock; nothing radioactive or fluid is sunk); nothing is left over
G2 layout   assignment, no backflow, tier availability, 3D collisions, walkability, headroom, stair rise, tile fit;
            every belt, lift, pipe and pump tier in the unlock basis (G2 facility too)
The game data for the basis checks: SF_GAME_DATA, else the references copy next to this repo.
G3 drawings DXF audit results (from cad.py)
G4 blueprint offline blueprint verification (from tile-bp.mjs)
A gate passes only when every check marked hard passes. Soft checks are reported as warnings.
"""
import json, os, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))

TIER_CAP = {"Mk1": 60, "Mk2": 120, "Mk3": 270, "Mk4": 480, "Mk5": 780, "Mk6": 1200}
TEMPLATE_TIERS = {"Mk1", "Mk2", "Mk3", "Mk4"}   # tiers we have blueprint templates for (tools/bp-lab downloads)
DESIGNER = {"mk1": 32, "mk2": 40, "mk3": 48}


def game_data():
    p = os.environ.get("SF_GAME_DATA") or os.path.join(HERE, "../../references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json")
    return json.load(open(p))["gameData"] if os.path.exists(p) else None


def basis_of(meta, start_dir, gd=None):
    """Tier sets of the unlock basis named in a masterplan.json meta or a layout's meta.facility: {belts, lifts, pipes,
    pumps, miners} -> set of tiers, plus the pump and miner classes. None when there is no basis to check against."""
    if not meta or "tier" not in meta:
        return None
    sys.path.insert(0, HERE)   # our own modules (-I drops the script dir)
    import techlevel
    gd = gd or game_data()
    if gd is None:   # no game data: fall back to the tiers the master plan recorded
        t = meta.get("tiers")
        return {k: set(v) for k, v in t.items()} if t else None
    tl = techlevel.from_meta(gd, meta, start_dir)
    out = {k: {t["tier"] for t in tl[k]} for k in ("belts", "lifts", "pipes", "pumps", "miners")}
    out["pumpClasses"] = {t["class"] for t in tl["pumps"]}
    out["minerClasses"] = {t["class"] for t in tl["miners"]}
    out["basis"] = tl["basis"]
    return out


def tiers_outside(lay, B):
    """Every belt, lift, riser, pipe, pump and miner of a layout whose tier is not in the basis B."""
    bad = []
    for f in lay["floors"]:
        for b in f.get("belts", []):
            if b.get("tier") not in B["belts"]:
                bad.append(f"belt {b['id']} {b.get('tier')}")
        for l in f.get("lifts", []) + f.get("risers", []):
            if l.get("tier") not in B["lifts"]:
                bad.append(f"lift {l.get('machine') or l.get('stream')} {l.get('tier')}")
        for p in f.get("pipes", []):
            if p.get("tier") not in B["pipes"]:
                bad.append(f"pipe {p['id']} {p.get('tier')}")
        for n in f.get("fluidNodes", []):
            if n.get("kind") == "pump" and (n.get("tier") not in B["pumps"] or ("pumpClasses" in B and n.get("class") not in B["pumpClasses"])):
                bad.append(f"pump {n.get('class')} {n.get('tier')}")
        for m in f.get("machines", []):
            if m.get("class", "").startswith("Build_MinerMk") and "minerClasses" in B and m["class"] not in B["minerClasses"]:
                bad.append(f"miner {m['tag']} {m['class']}")
    return bad


def check(name, ok, detail="", hard=True):
    return {"name": name, "pass": bool(ok), "hard": hard, "detail": detail}


def gate(checks):
    return {"pass": all(c["pass"] for c in checks if c["hard"]), "warnings": [c["name"] for c in checks if not c["pass"] and not c["hard"]], "checks": checks}


RADIOACTIVE_WASTE = {"Uranium Waste", "Plutonium Waste"}


def g1(plan):
    if plan.get("calibration"):
        return gate([check("calibration plan: mass balance not required", True, "calibration build; inputs delivered by hand", hard=False)])
    if plan.get("schema", 1) >= 2:
        return g1_v2(plan)
    return g1_v1(plan)


def g1_v2(plan):
    """G1 for solver plans with by-products, fluids, delivered products, exports and external inputs (schema 2)."""
    tol = lambda v: 0.005 * max(1.0, abs(v)) + 0.02
    made, used, fluid = defaultdict(float), defaultdict(float), {}
    steps = {s["item"]: s for s in plan["steps"]}
    for s in plan["steps"]:
        for p in s.get("products") or [{"item": s["item"], "perMin": s["ratePerMin"], "fluid": False}]:
            made[p["item"]] += p["perMin"]; fluid[p["item"]] = bool(p.get("fluid"))
        for g in s["inputs"]:
            used[g["item"]] += g["perMin"]; fluid.setdefault(g["item"], bool(g.get("fluid")))
    for r in plan.get("raw", []):
        made[r["item"]] += r["perMin"]
    for e in plan.get("external", []):
        made[e["item"]] += e["perMin"]
    for p in plan.get("products", []):
        used[p["item"]] += p["perMin"]
    for e in plan.get("exports", []):
        used[e["item"]] += e["perMin"]
    bad = [f"{k}: supplied {made[k]:.2f}, used {used[k]:.2f}" for k in sorted(set(made) | set(used)) if abs(made[k] - used[k]) > tol(used[k])]
    prods = {p["item"]: p["perMin"] for p in plan.get("products", [])}
    want = {plan["target"]: plan["ratePerMin"], **((plan.get("solver") or {}).get("also") or {})}
    deliv = [f"{k}: {prods.get(k, 0)} of {v}" for k, v in want.items() if abs(prods.get(k, 0.0) - v) > tol(v)]
    srcs = [f"{s['item']} <- {g['item']}: sources {sum(x['perMin'] for x in g.get('sources', [])):.2f} of {g['perMin']}"
            for s in plan["steps"] for g in s["inputs"] if abs(sum(x["perMin"] for x in g.get("sources", [])) - g["perMin"]) > tol(g["perMin"])]
    srcs += [f"deliver {p['item']}: from {sum(x['perMin'] for x in p.get('from', [])):.2f} of {p['perMin']}"
             for p in plan.get("products", []) if abs(sum(x["perMin"] for x in p.get("from", [])) - p["perMin"]) > tol(p["perMin"])]
    dests = [f"{s['item']} -> {p['item']}: destinations {sum(t['perMin'] for t in p.get('to', [])):.2f} of {p['perMin']}"
             for s in plan["steps"] for p in s.get("products", []) if abs(sum(t["perMin"] for t in p.get("to", [])) - p["perMin"]) > tol(p["perMin"])]
    pol = (plan.get("solver") or {}).get("byproductPolicy") or {}
    exports = {e["item"]: e for e in plan.get("exports", [])}
    outlet = []
    for s in plan["steps"]:
        for p in s.get("products", []):
            for t in p.get("to", []):
                k = t.get("kind")
                if k == "step":
                    if t["to"] not in steps:
                        outlet.append(f"{p['item']} from {s['item']} goes to {t['to']}, which is not a step of the plan")
                    elif not any(g["item"] == p["item"] for g in steps[t["to"]]["inputs"]):
                        outlet.append(f"{p['item']} from {s['item']} goes to {t['to']}, which does not use it")
                elif k in ("dock", "sink", "store"):
                    if p["item"] not in exports or exports[p["item"]]["to"] != k:
                        outlet.append(f"{p['item']} from {s['item']} goes to the {k}, but the plan exports no {p['item']} there")
                    if pol.get(p["item"], k) != k:
                        outlet.append(f"{p['item']} goes to the {k}; its by-product policy is {pol[p['item']]}")
                elif k != "deliver":
                    outlet.append(f"{p['item']} from {s['item']}: unknown destination {t}")
    for e in plan.get("exports", []):
        if e["to"] not in ("dock", "sink", "store"):
            outlet.append(f"export {e['item']} to {e['to']}: not an outlet")
        if (e.get("fluid") or fluid.get(e["item"])) and e["to"] != "dock":
            outlet.append(f"{e['item']} is a fluid: only the dock (a fluid buffer) can take it, not the {e['to']}")
        if e["to"] == "sink" and e["item"] in RADIOACTIVE_WASTE:
            outlet.append(f"{e['item']} is radioactive: it cannot be sunk")
    left = [f"{x['item']} {x['perMin']}/min" for x in plan.get("surplus", [])]
    fluid_left = [k for k in left if fluid.get(k.rsplit(" ", 1)[0])]
    clocks = [f"{s['item']} {s['clock']}" for s in plan["steps"] if not (0.01 <= s["clock"] <= 1.0 + 1e-9)]
    counts = [s["item"] for s in plan["steps"] if s["machines"] < 1 or s["machines"] < s["machinesExact"] - 1e-6]
    raw_ok = all(r["perMin"] > 0 for r in plan.get("raw", []))
    nbp = sum(len(s.get("byproducts", [])) for s in plan["steps"])
    return gate([
        check("mass balance per item: products, by-products, raw, external = inputs, deliveries, exports (0.5 %)", not bad,
              "; ".join(bad) or f"{len(set(made) | set(used))} items balanced ({nbp} by-product streams, {len(plan.get('exports', []))} exports, "
              f"{len(plan.get('external', []))} external inputs)"),
        check("delivered products match the target and the extra products", not deliv, "; ".join(deliv) or ", ".join(f"{k} {v:g}/min" for k, v in prods.items())),
        check("every input's sources and every delivery sum to its rate", not srcs, "; ".join(srcs[:8]) or "ok"),
        check("every product's and by-product's destinations sum to its rate", not dests, "; ".join(dests[:8]) or "ok"),
        check("every by-product goes to a consumer in the plan or to the outlet its policy allows (fluids: never sunk or stored)", not outlet, "; ".join(outlet[:8]) or "ok"),
        check("nothing left over (no fluid in surplus)", not left, "; ".join(left) + (" (fluid: " + ", ".join(fluid_left) + ")" if fluid_left else "") if left else "ok"),
        check("clock speeds within 1-100 % (no power shards needed)", not clocks, "; ".join(clocks) or "ok"),
        check("machine counts cover demand", not counts, ", ".join(counts) or "ok"),
        check("raw resources listed", raw_ok, ", ".join(f"{r['item']} {r['perMin']}/min" for r in plan.get("raw", [])) or "none (every input comes from outside)"),
    ])


def g1_v1(plan):
    prod = {s["item"]: s["ratePerMin"] for s in plan["steps"]}
    cons = defaultdict(float)
    for s in plan["steps"]:
        for i in s["inputs"]:
            cons[i["item"]] += i["perMin"]
    cons[plan["target"]] += plan["ratePerMin"]
    surplus = {x["item"] for x in plan.get("surplus", [])}
    bad = [f"{k}: made {prod[k]:.2f}, used {cons[k]:.2f}" for k in prod
           if (prod[k] < cons[k] - 0.005 * max(1, cons[k])) or (k not in surplus and prod[k] > cons[k] + 0.005 * max(1, cons[k]))]
    clocks = [f"{s['item']} {s['clock']}" for s in plan["steps"] if not (0.01 <= s["clock"] <= 1.0 + 1e-9)]
    counts = [s["item"] for s in plan["steps"] if s["machines"] < 1 or s["machines"] < s["machinesExact"] - 1e-6]
    raw_ok = all(r["perMin"] > 0 for r in plan["raw"])
    return gate([
        check("mass balance (production = consumption, 0.5 %)", not bad, "; ".join(bad) or f"{len(prod)} items balanced"),
        check("clock speeds within 1-100 % (no power shards needed)", not clocks, "; ".join(clocks) or "ok"),
        check("machine counts cover demand", not counts, ", ".join(counts) or "ok"),
        check("raw resources listed", raw_ok, ", ".join(f"{r['item']} {r['perMin']}/min" for r in plan["raw"])),
    ])


def boxes_for(f):
    """Axis-aligned boxes (x0, y0, z0, x1, y1, z1) for collision tests, with ids and grouping keys for intended contacts."""
    out = []
    add = lambda kind, ident, b, **k: out.append({"kind": kind, "id": ident, "b": b, **k})
    for m in f["machines"]:
        add("machine", m["tag"], (m["x"] - m["w"] / 2, m["y"] - m["l"] / 2, 0, m["x"] + m["w"] / 2, m["y"] + m["l"] / 2, m["h"]), machine=m["tag"])
    for lf in f["lifts"]:
        z0, z1 = sorted((lf["z0"], lf["z1"]))
        add("lift", f"lift {lf['machine']}/{lf['port']}{lf['kind'][0]}", (lf["x"] - .9, lf["y"] - .9, z0 - .5, lf["x"] + .9, lf["y"] + .9, z1 + .5), machine=lf["machine"])
    for r in f["risers"]:
        add("riser", f"riser {r['stream']}", (r["x"] - .9, r["y"] - .9, min(r["z0"], r["z1"]), r["x"] + .9, r["y"] + .9, min(f["height"], max(r["z0"], r["z1"]))), stream=r["stream"])
    for o in f["openings"]:
        if o.get("slab"):
            add("riser", f"riser-in {o['stream']}", (o["x"] - .9, o["y"] - .9, 0, o["x"] + .9, o["y"] + .9, f["zBus"]), stream=o["stream"])
    for n in f["nodes"]:
        add("node", f"{n['kind']} {n['lane']}@{n['x']:.1f}", (n["x"] - 1, n["y"] - 1, n["z"] - .5, n["x"] + 1, n["y"] + 1, n["z"] + 1.0), lane=n["lane"], machine=n.get("machine"), stream=n.get("stream"))
    for b in f["belts"]:
        for k, (p, q) in enumerate(zip(b["points"], b["points"][1:])):
            if abs(p[2] - q[2]) > 1e-6:   # vertical run = a lift in a feeder
                z0, z1 = sorted((p[2], q[2]))
                bb = (p[0] - .9, p[1] - .9, z0, p[0] + .9, p[1] + .9, z1)
            else:
                (xa, xb), (ya, yb) = sorted((p[0], q[0])), sorted((p[1], q[1]))
                if xb - xa > yb - ya:
                    xa, xb, ya, yb = xa + 1.0, xb - 1.0, ya - .6, yb + .6   # belt ends meet nodes and lifts: shrink the ends
                else:
                    xa, xb, ya, yb = xa - .6, xb + .6, ya + 1.0, yb - 1.0
                if xb <= xa or yb <= ya:
                    continue
                bb = (xa, ya, p[2] - .5, xb, yb, p[2] + .5)
            add("belt", f"{b['id']}#{k}", bb, lane=b["id"], stream=b["stream"], beltkind=b["kind"])
    for p in f["power"]["poles"]:
        add("pole", p["id"], (p["x"] - .3, p["y"] - .3, 0, p["x"] + .3, p["y"] + .3, 5.0))
    # pipes (process blocks, facilities; halls have none): 1 m thick, the ends shrunk 0.5 m where they meet a junction,
    # pump or connector; a pipe that ends at a machine's connector belongs to that machine (refinery connectors sit 1 m
    # inside its box, so the last 1.5 m of the drop is inside the box on purpose)
    for pp in f.get("pipes", []):
        tags = [e.get("tag") for e in (pp.get("from") or {}, pp.get("to") or {}) if isinstance(e, dict) and e.get("tag")]
        for k, (p, q) in enumerate(zip(pp["points"], pp["points"][1:])):
            d = [abs(q[i] - p[i]) for i in range(3)]
            ax = d.index(max(d))
            lo = [min(p[i], q[i]) - .5 for i in range(3)]
            hi = [max(p[i], q[i]) + .5 for i in range(3)]
            lo[ax] += 1.0; hi[ax] -= 1.0
            if hi[ax] <= lo[ax]:
                continue
            add("pipe", f"{pp['id']}#{k}", (lo[0], lo[1], lo[2], hi[0], hi[1], hi[2]), lane=pp["id"], stream=pp.get("stream") or pp["id"],
                machine=tags[0] if tags else None, machines=tags)
    for n in f.get("fluidNodes", []):
        add("fnode", f"{n['kind']} ({n['x']:.1f}, {n['y']:.1f})", (n["x"] - .9, n["y"] - .9, n["z"] - .9, n["x"] + .9, n["y"] + .9, n["z"] + .9),
            stream=n.get("stream"), lane=n.get("lane"), pipes=n.get("pipes", []))
    return out


def intended(a, b):
    if a["kind"] > b["kind"]:
        a, b = b, a
    if "pipe" in (a["kind"], b["kind"]) or "fnode" in (a["kind"], b["kind"]):
        if a["kind"] in ("pipe", "fnode") and b["kind"] in ("pipe", "fnode") and a.get("stream") and a.get("stream") == b.get("stream"):
            return True                                   # one pipe network: header, drops, junctions, pumps, valves
        if {a["kind"], b["kind"]} == {"fnode", "pipe"}:
            n, p = (a, b) if a["kind"] == "fnode" else (b, a)
            if p["lane"] in n.get("pipes", []):
                return True
        if "machine" in (a["kind"], b["kind"]):
            m, p = (a, b) if a["kind"] == "machine" else (b, a)
            return m["id"] in (p.get("machines") or [])  # a drop into its machine's connector
        return False
    if a.get("machine") and a.get("machine") == b.get("machine"):
        return True                                       # a machine and its own drop lifts and connectors' nodes
    if a.get("stream") and a.get("stream") == b.get("stream") and ("belt" in (a["kind"], b["kind"]) or {a["kind"], b["kind"]} == {"node", "riser"}):
        return True                                       # one distribution network: bus, taps, feeders; a riser ends on its bus splitter
    if a["kind"] == "belt" and b["kind"] == "node" and b["lane"] and (a["lane"] == b["lane"] or a["lane"].startswith(b["lane"] + "-")):
        return True
    if b["kind"] == "belt" and a["kind"] == "node" and a["lane"] and (b["lane"] == a["lane"] or b["lane"].startswith(a["lane"] + "-")):
        return True
    if {a["kind"], b["kind"]} == {"belt", "lift"} and a.get("machine") == b.get("machine"):
        return True
    return False


def collisions(f):
    bx = boxes_for(f)
    hits = []
    cell = 8.0
    grid = defaultdict(list)
    for i, o in enumerate(bx):
        x0, y0, _, x1, y1, _ = o["b"]
        for gx in range(int(x0 // cell), int(x1 // cell) + 1):
            for gy in range(int(y0 // cell), int(y1 // cell) + 1):
                grid[(gx, gy)].append(i)
    seen = set()
    for idx in grid.values():
        for a in range(len(idx)):
            for b in range(a + 1, len(idx)):
                i, j = idx[a], idx[b]
                if (i, j) in seen:
                    continue
                seen.add((i, j))
                A, B = bx[i], bx[j]
                ov = [min(A["b"][k + 3], B["b"][k + 3]) - max(A["b"][k], B["b"][k]) for k in range(3)]
                if min(ov) > 0.05 and not intended(A, B):
                    hits.append(f"{A['id']} x {B['id']} ({ov[0]:.1f}x{ov[1]:.1f}x{ov[2]:.1f} m)")
    return hits


def bus_flow(f):
    """Model check, independent of the engine's own bookkeeping: walk every header bus in its flow direction.
    Each splitter needs a source upstream (a riser, intake or merger at the start, or a merger before it); each merger needs
    a destination downstream (a splitter after it, or a riser, dispatch or junction at the end)."""
    P = lambda x, y: (round(x, 1), round(y, 1))
    feeds, sinks = defaultdict(set), defaultdict(set)
    for o in f["openings"]:
        if o.get("slab"):
            (feeds if o.get("dir", "up") == "up" else sinks)[P(o["x"], o["y"])].add(o["stream"])
    for r in f["risers"]:
        (sinks if r["dir"] == "up" else feeds)[P(r["x"], r["y"])].add(r["stream"])
    for b in f["belts"]:
        if b["kind"] == "intake":
            feeds[P(*b["points"][-1][:2])].add(b["stream"])
        if b["kind"] == "dispatch":
            sinks[P(*b["points"][0][:2])].add(b["stream"])
    for n in f["nodes"]:   # a bus that starts or ends at another lane's node (modular trunk junctions)
        (feeds if n["kind"] == "splitter" else sinks)[P(n["x"], n["y"])].add(n.get("stream"))
    bad = []
    for b in f["belts"]:
        if b["kind"] != "bus":
            continue
        (x0, y0, _), (x1, y1, _) = b["points"][0], b["points"][-1]
        par = lambda n: abs(n["x"] - x0) + abs(n["y"] - y0)
        ns = sorted((n for n in f["nodes"] if n["lane"] == b["id"]), key=par)
        have = b["stream"] in feeds.get(P(x0, y0), ())
        for n in ns:
            if n["kind"] == "merger":
                have = True
            elif not have:
                bad.append(f"{b['id']}: splitter at ({n['x']:.1f}, {n['y']:.1f}) has nothing upstream"); break
        need = b["stream"] in sinks.get(P(x1, y1), ())
        for n in reversed(ns):
            if n["kind"] == "splitter":
                need = True
            elif not need:
                bad.append(f"{b['id']}: merger at ({n['x']:.1f}, {n['y']:.1f}) has nothing downstream"); break
    return bad


def power_net(lay):
    lines = [tuple(l) for f in lay["floors"] for l in f["power"]["lines"]]
    deg = defaultdict(int)
    adj = defaultdict(set)
    for a, b in lines:
        deg[a] += 1; deg[b] += 1; adj[a].add(b); adj[b].add(a)
    poles = [p["id"] for f in lay["floors"] for p in f["power"]["poles"]]
    over = [f"{p} ({deg[p]})" for p in poles if deg[p] > 4]
    seen, todo = set(), [lay["floors"][0]["id"] + "-PR"]
    while todo:
        u = todo.pop()
        if u in seen:
            continue
        seen.add(u); todo.extend(adj[u] - seen)
    dark = [m["tag"] for f in lay["floors"] for m in f["machines"] if m["tag"] not in seen]
    return over, dark


def g2(plan, lay, basis=None):
    issues = lay["issues"]
    st = lay["stats"]
    floors = lay["floors"]
    assign = [i for i in issues if "assigned" in i or "unknown step" in i]
    over_tier = [f"{b['id']} {b['rate']}/min > {b['tier']}" for f in floors for b in f["belts"] if b["rate"] > TIER_CAP.get(b["tier"], 0) + 1e-6]
    no_tpl = sorted({b["tier"] for f in floors for b in f["belts"]} - TEMPLATE_TIERS)
    hits = {f["id"]: collisions(f) for f in floors}
    nhits = sum(len(h) for h in hits.values())
    unreach = [f"{f['id']}: {', '.join(f['walk']['unreachable'])}" for f in floors if f["walk"]["unreachable"]]
    rise_ok = all(abs(f["height"] / 4 - round(f["height"] / 4)) < 1e-6 for f in floors)
    flights = len(lay["stair"]["flights"]) * 4 == round(lay["building"]["height"])
    S = DESIGNER[st["tiles"]["designer"] or "mk1"]   # no designer (tier < 4): cut into 32 m build sections
    big = [f"{t['id']} {t['size']}" for t in lay["tiles"] if max(t["size"]) > S + 1e-6]
    deep = [i for i in issues if "deeper than" in i]
    flow = [i for i in issues if i.startswith("bus ")] + [x for f in floors for x in bus_flow(f)]
    over, dark = power_net(lay)
    xs = sorted({s["x"] for s in lay["streams"]})
    pitch = min([b - a for a, b in zip(xs, xs[1:])] + [99])
    power = sum(f["powerMW"] for f in floors)
    plan_power = sum(s["powerMW"] for s in plan["steps"])
    machines = sum(len(f["machines"]) for f in floors)
    return gate([
        check("every process step on exactly one floor", not assign, "; ".join(assign) or "ok"),
        check("no backflow (intermediates only move up)", not st["streams"]["backflow"], ", ".join(st["streams"]["backflow"]) or "ok"),
        check("belt and lift tiers carry their rates", not over_tier, "; ".join(over_tier[:10]) or "ok"),
        check("belt tiers have blueprint templates (Mk1-Mk4)", not no_tpl, ", ".join(no_tpl) or "ok", hard=False),
        *([check(f"every belt, lift and pipe tier is in the unlock basis ({basis.get('basis', 'tier')})", not tiers_outside(lay, basis),
                 "; ".join(tiers_outside(lay, basis)[:8]) or "ok")] if basis else []),
        check("no 3D collisions (machines, lifts, risers, splitters, mergers, belts, poles)", nhits == 0,
              "; ".join(f"{k}: {h[:6]}" for k, h in hits.items() if h) or "0 collisions"),
        check("walkable: every machine reachable on foot from the stair", not unreach, "; ".join(unreach) or
              ", ".join(f"{f['id']} {f['walk']['reachable']}/{f['walk']['machines']}, max walk {f['walk']['maxWalkM']} m" for f in floors)),
        check("headroom under overhead belts >= 2.5 m", st["headroomM"] >= 2.5, f"{st['headroomM']} m"),
        check("floor heights are whole stair flights (4 m)", rise_ok and flights, ", ".join(f"{f['id']} {f['height']:.0f} m" for f in floors)),
        check(f"every tile fits the {st['tiles']['designer']} designer ({S} m)" if st["tiles"]["designer"] else f"every build section fits {S} m (no designer)", not big, "; ".join(big) or f"{st['tiles']['count']} tiles"),
        check("row bands fit inside a tile (no connector couplings)", not deep, "; ".join(deep) or "ok"),
        check("header buses flow one way; every tap fed, every join drained", not flow, "; ".join(flow[:8]) or "ok"),
        check("power poles within Mk1 limit (4 connections)", not over, ", ".join(over) or "ok"),
        check("every machine powered from the L1 riser pole (incl. floor-to-floor links)", not dark, f"{len(dark)} unpowered: {', '.join(dark[:8])}" if dark else "ok"),
        check("header column pitch >= 3 m (lane lifts clear the next bus)", pitch >= 3.0 - 1e-6, f"min {pitch:.1f} m"),
        check("all machines placed", machines == sum(s["machines"] for s in plan["steps"]), f"{machines} placed"),
        check("power matches plan", abs(power - plan_power) < 1.0, f"{power:.1f} MW in layout vs {plan_power:.1f} MW in plan"),
        check("tile couplings to stitch", True, f"{st['tiles']['couplings']['belt']} belt, {st['tiles']['couplings']['lift']} lift", hard=False),
    ])


def g3(cad):
    audits = cad.get("audit", {})
    errs = {k: v for k, v in audits.items() if (v.get("errors") if isinstance(v, dict) else v)}
    return gate([check("DXF audit: no errors", not errs, json.dumps(errs)[:400] or "ok"),
                 check("drawings written", bool(cad.get("files")), f"{len(cad.get('files', []))} files")])


def g5(rep_):
    s = rep_.get("summary", {})
    return gate([
        check("as-built: every model machine found in the save", s.get("machinesFound", 0) == s.get("machinesModel", -1), f"{s.get('machinesFound')}/{s.get('machinesModel')}"),
        check("as-built: position error <= 0.5 m", s.get("maxPosErrM", 99) <= 0.5, f"max {s.get('maxPosErrM')} m, mean {s.get('meanPosErrM')} m"),
        check("as-built: machine ports connected >= 95 %", s.get("portsConnectedPct", 0) >= 95, f"{s.get('portsConnectedPct')} %"),
        check("calibration offsets measured", bool(rep_.get("calibration", {}).get("ports")), f"{len(rep_.get('calibration', {}).get('ports', {}))} machine types", hard=False),
    ])


# tile-bp problems that make the build wrong (not just uncalibrated): unfed or dangling belts, unmatched couplings, poles over
# their limit, floors without power, belts or lifts the game won't accept
BP_BLOCKING = {"coupling-unmatched", "dangling", "feed-missing", "pole-limit", "power-link-missing", "power-end", "riser-no-hole",
               "split-missing", "double", "belt-slope", "belt-long", "lift-short", "clearance-bus", "ports", "node-yaw",
               "designer-class", "pipe-dangling", "pipe-over-capacity", "pipe-head",
               # process machines on the facility path (Refinery, ...): connectors the recipe uses left open, ports that disagree
               # with buildings.json, a recipe path that is not the game's (recipe-paths.json), and tiers the unlock basis lacks;
               # class-locked: any building class written that the basis has not unlocked (AWESOME shop items included)
               "machine-belt-unfed", "machine-pipe-unfed", "port-mismatch", "recipe-path-wrong", "recipe-missing",
               "pipe-tier-locked", "pump-tier-locked", "belt-tier-locked", "lift-tier-locked", "buffer-locked", "class-locked"}


def g4(bp):
    v = bp.get("verify", bp)
    ok = v.get("pass", v.get("ok"))
    probs = bp.get("layoutProblems", [])
    block = [p for p in probs if p["code"] in BP_BLOCKING]
    warn = [p for p in probs if p["code"] not in BP_BLOCKING]
    cp = bp.get("couplings", {})
    return gate([
        check("blueprints verified offline (round trip, counts, bounds, references)", bool(ok), json.dumps({k: v[k] for k in list(v)[:6]})[:600]),
        check("no blocking build problems", not block, "; ".join(f"{p['code']} x{p['count']}: {p['example']}" for p in block)[:1200] or "none"),
        check("every coupling matched", cp.get("matched") == cp.get("total"), f"{cp.get('matched')}/{cp.get('total')}"),
        check("calibration warnings (check in game)", not warn, "; ".join(f"{p['code']} x{p['count']}" for p in warn) or "none", hard=False),
    ])


def g0(mp, basis=None, gd=None, start_dir="."):
    """G0 master plan: masterplan.py's own checks, re-checked here from masterplan.json alone (and the plans next to it):
    tiers in the unlock basis, the grid's spare capacity, every target delivered at a dock, external inputs declared, and no
    fluid on a belt, truck, drone or freight wagon."""
    g = mp["gates"]["G0 master plan"]
    extra = []
    if basis:   # independent of masterplan.py's own bookkeeping: every link and miner tier is in the unlock basis
        bad = []
        for l in mp["links"]:
            for b in l.get("belts", []):
                if b.get("tier") not in basis["belts"]:
                    bad.append(f"{l['id']} belt {b.get('tier')}")
            for p in l.get("pipes", []):
                if p.get("tier") not in basis["pipes"]:
                    bad.append(f"{l['id']} pipe {p.get('tier')}")
            for p in l.get("pumps", []):
                if p.get("tier") not in basis["pumps"]:
                    bad.append(f"{l['id']} pump {p.get('tier')}")
        for s in mp["sites"]:
            for n in s.get("nodes", []):
                if n.get("fluid"):   # oil: the extractor class in the basis, the collector a pipe tier
                    if basis.get("buildings") and n.get("minerClass") not in basis["buildings"]:
                        bad.append(f"{s['id']} {n.get('id')} extractor {n.get('miner')}")
                    if n.get("collectorTier") and n["collectorTier"] not in basis["pipes"]:
                        bad.append(f"{s['id']} {n.get('id')} collector pipe {n['collectorTier']}")
                    continue
                if n.get("miner") not in basis["miners"]:
                    bad.append(f"{s['id']} {n.get('id')} miner {n.get('miner')}")
                if n.get("collectorTier") and n["collectorTier"] not in basis["belts"]:
                    bad.append(f"{s['id']} {n.get('id')} collector {n['collectorTier']}")
            w = s.get("water") or {}
            if w.get("pipe") and w["pipe"] not in basis["pipes"]:
                bad.append(f"{s['id']} water pipe {w['pipe']}")
            if w.get("pump") and w["pump"] not in basis["pumps"]:
                bad.append(f"{s['id']} water pump {w['pump']}")
        extra.append(check(f"every link, miner, pipe and pump tier is in the unlock basis ({basis.get('basis', mp['meta'].get('unlocks', {}).get('basis', 'tier'))})",
                           not bad, "; ".join(bad[:8]) or "ok"))
    pw = mp.get("power") or {}
    if pw.get("source") == "grid":   # the grid's spare capacity is a hard limit; the number itself is an input
        req = pw["requiredMW"]   # (1 + marginPct) x demand
        extra.append(check(f"grid: demand {pw['totalDemandMW']} MW with the margin ({pw['requiredMW']} MW) is within the grid's spare capacity ({pw['spareMW']:g} MW, power.spareMW)",
                           req <= pw["spareMW"] + 1e-6 and not pw.get("overloadMW"), f"tie-in {pw.get('tieIn')}"))
        if not any("spare capacity" in w for w in mp.get("warnings", [])):
            extra.append(check(f"grid: the spare capacity {pw['spareMW']:g} MW is an input (power.spareMW), not read from the save: check it in the game", False, hard=False))
    elif not any(s["kind"] == "power" for s in mp["sites"]):
        extra.append(check("power: a supply is planned (a power plant, or power.source 'grid')", False, "no power site and no grid tie-in"))
    # every target is delivered at a dock: the hub's, or the output dock of a factory that makes it (no hub)
    sites = {s["id"]: s for s in mp["sites"]}
    bad = []
    for t in mp.get("targets", []):
        got = 0.0
        for sid in t.get("deliveredAt", []):
            s = sites.get(sid) or {}
            if s.get("kind") == "storage":
                it = (s.get("items") or {}).get(t["item"]) or {}
                got += it.get("in", 0.0) - it.get("out", 0.0)
            elif s.get("kind") == "production":
                got += (s.get("delivers") or {}).get(t["item"], 0.0)
        if got < t["rate"] - 1e-3:
            bad.append(f"{t['item']} {got:g} of {t['rate']:g}/min at {', '.join(t.get('deliveredAt', [])) or 'no dock'}")
    if "targets" in mp:
        extra.append(check("every target is delivered at a dock (hub, or the output dock of the factory that makes it)", not bad, "; ".join(bad) or "ok"))
    # yards (rail first, docs/13 principle 5): each receives its building materials over its window and its running inputs
    bad = []
    for s in mp["sites"]:
        if s["kind"] != "yard":
            continue
        need = {}
        for i, q in (s.get("build") or {}).items():
            need[i] = need.get(i, 0.0) + float(q) / float(s.get("windowMin") or 120.0)
        for i, r in (s.get("inputs") or {}).items():
            need[i] = need.get(i, 0.0) + float(r)
        for i, r in need.items():
            got = (s.get("receives") or {}).get(i, 0.0)
            if got < r - 0.02:
                bad.append(f"{s['id']} {i} {got:g} of {r:.2f}/min")
    if any(s["kind"] == "yard" for s in mp["sites"]):
        extra.append(check("every yard receives its building materials and running inputs from the hub", not bad, "; ".join(bad[:6]) or "ok"))
    cap = ((mp.get("rail") or {}).get("capacity") or {})
    if cap.get("segmentRoomX") is not None:   # scalable: the trunk carries at least twice today's trains
        extra.append(check(f"rail trunk has room to grow: {cap['segmentRoomX']:g}x today's trains on the busiest segment (at least 2x)",
                           cap["segmentRoomX"] >= 2.0, "add cars, then trains; block signals " + ("on" if cap.get("signals") else "not unlocked")))
    # external inputs: everything a plan draws from outside is declared on its site (supply external, within the declared rate)
    bad = []
    for s in mp["sites"]:
        if s["kind"] != "production" or not s.get("plan"):
            continue
        pf = os.path.join(start_dir, s["plan"])
        if not os.path.exists(pf):
            continue
        plan = json.load(open(pf))
        decl = s.get("external") or {}
        for e in plan.get("external", []):
            d = decl.get(e["item"])
            if not d or d.get("supply") != "external":
                bad.append(f"{s['id']} draws {e['item']} {e['perMin']:g}/min from outside but does not declare it")
            elif d.get("declared") is not None and e["perMin"] > float(d["declared"]) + 1e-3:
                bad.append(f"{s['id']} {e['item']} {e['perMin']:g}/min is above the declared {d['declared']:g}/min")
    extra.append(check("external inputs are declared at the input docks (supply external, within the declared rate)", not bad, "; ".join(bad[:6]) or "ok"))
    # fluids ride pipes or fluid vehicles only
    if gd:
        form = {v.get("displayName"): (v.get("form") or "solid") for v in {**gd.get("resources", {}), **gd["items"]}.values()}
        bad = []
        for l in mp["links"]:
            for it in l.get("items", []):
                fl = form.get(it["item"], "solid") not in ("solid", "RF_SOLID")
                if fl and l["mode"] in ("belt", "truck", "drone"):
                    bad.append(f"{l['id']} {it['item']} on a {l['mode']}")
                elif fl and l["mode"] == "train" and not (l.get("platform") == "fluid" or it.get("wagon") == "fluid" or l.get("fluid")):
                    bad.append(f"{l['id']} {it['item']} in a freight wagon")
                elif not fl and l["mode"] == "pipe":
                    bad.append(f"{l['id']} solid {it['item']} in a pipe")
        extra.append(check("no fluid on a belt, truck, drone or freight wagon (and no solid in a pipe)", not bad, "; ".join(bad[:6]) or "ok"))
    return gate([check(f, False) for f in g["failed"]] + extra + [check("master plan: every G0 check", g["pass"], f"{len(mp['sites'])} sites, {len(mp['links'])} links")]
                + [check(w, False, hard=False) for w in mp.get("warnings", [])])


def g2_facility(gd, lay, start_dir=".", plan=None):
    """Re-run facility.py's checks on a power, storage or outpost model (it has no G1 plan: the master plan balances it),
    or on a process block (block.py; its plan given with --plan). Blocks also get the 3D collision test on what goes into the
    blueprint (machines, lifts, belts, pipes, junctions; hand-placed and hand-routed items excluded)."""
    sys.path.insert(0, HERE)   # our own modules (-I drops the script dir)
    import facility
    import techlevel
    mf = lay["meta"]["facility"]
    # the layout's unlock basis (meta.facility.unlocks; older layouts: the tier and MAM names)
    tl = techlevel.from_meta(gd, dict(mf, mam=mf.get("mam") or "none"), start_dir)
    ctx = facility.Ctx(gd, tl, mf.get("unlocks"))
    ctx.issues = list(lay.get("issues", []))
    r = facility.check(lay, ctx, mf.get("designer", tl["designer"]), plan=plan)["G2 facility"]
    bad = tiers_outside(lay, basis_of(mf, start_dir, gd))
    extra = []
    if mf["kind"] == "block":
        f = lay["floors"][0]
        off = {m["tag"] for m in f["machines"] if m.get("handPlaced") and not m.get("onSlab")}
        bf = dict(f, machines=[m for m in f["machines"] if m["tag"] not in off], belts=[b for b in f["belts"] if not b.get("handRouted")],
                  pipes=[p for p in f["pipes"] if not p.get("handRouted")], fluidNodes=[n for n in f["fluidNodes"] if not n.get("handPlaced")],
                  power=dict(f["power"], poles=[p for p in f["power"]["poles"] if not p.get("handPlaced")]))
        hits = collisions(bf)
        extra.append(check("no 3D collisions (machines, lifts, belts, pipes, junctions; connections exempt)", not hits, "; ".join(hits[:8]) or "ok"))
    return gate([check(f, False) for f in r["failed"]] + [check("facility: every G2 check", r["pass"], mf["kind"] + " " + mf["id"])]
                + [check(f"every belt, lift, pipe and pump tier is in the unlock basis ({tl['basis']})", not bad, "; ".join(bad[:8]) or "ok")]
                + extra + [check(w, False, hard=False) for w in r["warnings"]])


if __name__ == "__main__":
    out = {}
    if sys.argv[1] == "--masterplan":
        mp_ = json.load(open(sys.argv[2]))
        d_ = os.path.dirname(os.path.abspath(sys.argv[2]))
        gd_ = game_data()
        out = {"G0 master plan": g0(mp_, basis_of(mp_["meta"], d_, gd_), gd_, d_)}
        if "--cad" in sys.argv:   # the regional site plan
            out["G3 drawings"] = g3(json.load(open(sys.argv[sys.argv.index("--cad") + 1])))
        json.dump(out, open(sys.argv[3], "w"), indent=1)
        print(json.dumps({k: {"pass": v["pass"], "failed": [c["name"] for c in v["checks"] if not c["pass"] and c["hard"]]} for k, v in out.items()}))
        sys.exit(0)
    if sys.argv[1] == "--plan":   # G1 only, on a solver plan
        out = {"G1 plan": g1(json.load(open(sys.argv[2])))}
        json.dump(out, open(sys.argv[3], "w"), indent=1)
        print(json.dumps({k: {"pass": v["pass"], "failed": [c["name"] for c in v["checks"] if not c["pass"] and c["hard"]],
                              "warnings": len(v["warnings"])} for k, v in out.items()}))
        sys.exit(0)
    if sys.argv[1] == "--facility":
        gd, lay = json.load(open(sys.argv[2]))["gameData"], json.load(open(sys.argv[3]))
        start = os.path.dirname(os.path.abspath(sys.argv[3]))
        plan_ = json.load(open(sys.argv[sys.argv.index("--plan") + 1])) if "--plan" in sys.argv else None
        sys.argv = sys.argv[:1] + sys.argv[2:]
        out = {"G1 plan": g1(plan_)} if plan_ else {}     # a process block: its plan's G1 too
        out["G2 facility"] = g2_facility(gd, lay, start, plan_)
    else:
        plan, lay = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
        mf = (lay.get("meta") or {}).get("facility")   # a base run's plant carries its unlock basis; a lone plant has none to check
        out = {"G1 plan": g1(plan), "G2 layout": g2(plan, lay, basis_of(mf, os.path.dirname(os.path.abspath(sys.argv[2]))) if mf else None)}
    if "--cad" in sys.argv:
        out["G3 drawings"] = g3(json.load(open(sys.argv[sys.argv.index("--cad") + 1])))
    if "--asbuilt" in sys.argv:
        out["G5 as-built"] = g5(json.load(open(sys.argv[sys.argv.index("--asbuilt") + 1])))
    if "--bp" in sys.argv:
        out["G4 blueprint"] = g4(json.load(open(sys.argv[sys.argv.index("--bp") + 1])))
    json.dump(out, open(sys.argv[3], "w"), indent=1)
    print(json.dumps({k: {"pass": v["pass"], "failed": [c["name"] for c in v["checks"] if not c["pass"] and c["hard"]],
                          "warnings": len(v["warnings"])} for k, v in out.items()}))
