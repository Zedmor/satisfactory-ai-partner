"""Shared fluid code for the facility models (facility.py power plants) and the process blocks (block.py).
Pipes, Cross junctions, drops to machine ports, hand-placed water extractors with hand-routed mains and the terrain
manifold, the pump rule and pipe tiers by need. Every function appends to a floor dict f (the layout.json floor schema):
f["pipes"] (id, kind, fluid, rate, tier, points [[x, y, z]], from, to), f["fluidNodes"] (junctions, valves, pumps, buffers),
f["machines"] (extractors). Local metres as in layout.py (x east, y north, z up). A ctx is a facility.Ctx (unlock basis:
ctx.pipe(q) is the cheapest unlocked pipe for q m3/min; ctx.tl["pumps"] the unlocked pumps, cheapest first).

Conventions:
  - a pipe ends at a machine's connector point (q["face"], z = connector height); q["x"], q["y"] is the last bend, beyond
    the face along the connector normal (facility.mk);
  - a header carries a group of consumers; every consumer but the last takes its drop from a Cross junction on the header,
    the last one takes the header's end;
  - sources (water extractors, machine outputs) give 10 m of head: a pipe that rises more than that above its source needs a
    pump (EXTRACTOR_HEAD); Cross junctions take at most 4 pipes;
  - pumps stand on the climb, never at its top: the first within the source's head (at the foot when the rest of the chain
    still reaches from there), each further one within the head of the pump before it, 1 m to spare (PUMP_MARGIN);
    pump_chain plans the fewest pumps of one tier, place_pumps puts them on a pipe's points, head_check verifies a floor.
    Head lifts (source 10 m, pump Mk1 20 m, Mk2 50 m) are estimates (docs/12 section 5), not calibrated (docs/07).
"""
import math
from collections import defaultdict

EXTRACTOR_HEAD = 10.0     # m of head lift at every source (extractors, machine outputs)
PUMP_MARGIN = 1.0         # a pump stands at least 1 m below where the head before it runs out
CROSS = "Build_PipelineJunction_Cross_C"
WATER_X = "Build_WaterPump_C"
CROSS_MAX = 4


def pipe(f, pid, kind, fluid, rate, pts, ctx, tier=None, **kw):
    """Append a pipe; its tier is the cheapest unlocked one for the rate unless given."""
    p = {"id": pid, "kind": kind, "fluid": fluid, "rate": rate, "tier": tier or ctx.pipe(rate)["tier"], "points": pts, **kw}
    f["pipes"].append(p)
    return p


def junction(f, x, y, z, tier, pipes, **kw):
    n = {"kind": "junction", "class": CROSS, "x": x, "y": y, "z": z, "yaw": 0, "tier": tier, "pipes": pipes, **kw}
    f["fluidNodes"].append(n)
    return n


def groups_by_capacity(consumers, each, pipe_rate):
    """Consumers grouped so one header of the given capacity feeds each group (each consumer takes `each`)."""
    per = max(1, int(pipe_rate // each))
    return [consumers[i:i + per] for i in range(0, len(consumers), per)]


def header_drops(f, hid, fluid, each, group, y, z, ctx, tier, port=lambda g: g["pipeIn"][0]):
    """Cross junctions on header hid (running along x at y, z) and one drop per consumer: from the header down the bend
    point to the connector (the last consumer takes the header's end, so it has no junction)."""
    for g in group:
        p = port(g)
        if g is not group[-1]:
            junction(f, p["x"], y, z, tier, [hid, f"{hid}-{g['tag']}"])
        f["pipes"].append({"id": f"{hid}-{g['tag']}", "kind": "lane-in", "fluid": fluid, "rate": each, "tier": ctx.pipe(each)["tier"],
                           "points": [[p["x"], y, z], [p["x"], p["y"], z], [p["x"], p["y"], p["z"]], [p["face"][0], p["face"][1], p["z"]]],
                           "from": {"pipe": hid, "at": [p["x"], y, z]}, "to": {"tag": g["tag"], "port": 0}})


def extractor_count(gd, q):
    return math.ceil(q / gd["buildings"][WATER_X]["extractionRatePerMin"] - 1e-9)


def hand_extractors(f, ctx, mk, q, k, place, main_pts, manifold, start=101, reason=None, yaw=0):
    """k hand-placed water extractors sharing q m3/min (same clock each), each with a hand-routed main to the manifold.
    place(j) -> (x, y) of extractor j; main_pts(j, po) -> the main's points after the extractor's own connector and bend
    (po = its pipeOut port). Returns the extractor machine dicts."""
    wx_rate = ctx.gd["buildings"][WATER_X]["extractionRatePerMin"]
    out = []
    for j in range(k):
        t = f"WX-{start + j}"
        x, y = place(j)
        wm = mk(t, WATER_X, x, y, yaw, handPlaced=True, reason=reason or "Water Extractors cannot be in blueprints: place on open water and connect by hand",
                clock=round(q / k / wx_rate, 4), powerMW=20.0 * (q / k / wx_rate) ** 1.321928, fluid="Water")
        f["machines"].append(wm); out.append(wm)
        po = wm["pipeOut"][0]
        f["pipes"].append({"id": f"WATER-MAIN-{t}", "kind": "handoff", "handRouted": True, "fluid": "Water", "rate": round(q / k, 3), "tier": ctx.pipe(q / k)["tier"],
                           "points": [[po["face"][0], po["face"][1], po["z"]], [po["x"], po["y"], po["z"]]] + main_pts(j, po),
                           "from": {"tag": t, "port": 0}, "to": {"node": manifold}})
    return out


def terrain_manifold(f, mid, x, y, z, tier, k, **kw):
    """The hand-placed Cross junction(s) on the terrain where k extractor mains merge (3 in / 1 out each, chained)."""
    n = {"id": mid, "kind": "junction", "class": CROSS, "x": x, "y": y, "z": z, "yaw": 0, "tier": tier, "handPlaced": True,
         "note": f"merge {k} mains: chain {max(1, math.ceil((k - 1) / 2))} Cross junction(s) by hand", **kw}
    f["fluidNodes"].append(n)
    return n


def pump_chain(table, rise, cap=None, head0=EXTRACTOR_HEAD, margin=PUMP_MARGIN):
    """Pumps in series up a climb of `rise` m above the source connector (pumps are needed when the rise is over the
    source's own head0). All pumps of one tier: the one that needs the fewest (the cheaper one on a tie). Each pump stands
    within the head before it with `margin` to spare (the source's head0, then the previous pump's head lift), and the last
    one's head reaches rise + margin. Positions are the lowest that keep that: the first pump at the foot of the climb
    (0 m) whenever the rest still reaches. cap: the highest point of the climb where a pump can stand (the top of the
    hand-routed main). Returns [(pump row, height above the source connector in m)]; [] when no pump is needed; None when a
    pump is needed and none is unlocked. A chain that cannot reach (cap too low) is returned short: head_check fails it."""
    if rise <= head0 + 1e-6:
        return []
    if not table:
        return None
    best = None
    for t in table:                       # cheapest first (techlevel order)
        hd = t["headLiftM"]
        if hd <= margin + 1e-6:
            continue
        hs, reach = [], head0
        while reach < rise + margin - 1e-6 and len(hs) < 40:
            h = reach - margin
            if cap is not None:
                h = min(h, cap)
            if hs and h <= hs[-1] + 1e-6:
                break                     # the climb on the main ends here: no higher spot for a pump
            hs.append(max(0.0, h)); reach = hs[-1] + hd
        key = (reach < rise + margin - 1e-6, len(hs))      # a chain that reaches first, then the fewest pumps
        if best is None or key < best[0]:
            best = (key, t, hs)
    _, t, hs = best
    hd = t["headLiftM"]
    low = [0.0] * len(hs)                 # lowest positions, from the top down, never above the forward ones
    nxt = rise + margin
    for k in reversed(range(len(hs))):
        low[k] = min(hs[k], max(0.0, nxt - hd))
        nxt = low[k] + margin
    return [(t, round(h, 3)) for h in low]


def point_at_height(pts, z):
    """The first point on polyline pts (from the source) on a rising segment at height z; at the foot of a climb, 0.5 m up
    the rising segment (a pump is inline, not on a bend). None when the polyline never rises through z."""
    for a, b in zip(pts, pts[1:]):
        if b[2] <= a[2] + 1e-9 or not (a[2] - 1e-6 <= z <= b[2] + 1e-6):
            continue
        seg = math.dist(a, b)
        t = (z - a[2]) / (b[2] - a[2])
        t = min(max(t, min(0.5, 0.5 / seg)), 1.0 - min(0.5, 0.5 / seg))
        return [round(a[i] + t * (b[i] - a[i]), 3) for i in range(3)]
    return None


def place_pumps(ctx, pts, z_src, chain, pid, start=101, **kw):
    """Pump nodes for a chain (pump_chain) on pipe pid with points pts (from the source connector at z_src). Each pump gets
    an id (PU-nnn, for its power line), its height above the source and its power."""
    out = []
    for k, (t, h) in enumerate(chain or []):
        pt = point_at_height(pts, z_src + h) or [round(v, 3) for v in pts[-1]]
        out.append({"id": f"PU-{start + k}", "kind": "pump", "class": t["class"], "x": pt[0], "y": pt[1], "z": pt[2], "yaw": 0, "tier": t["tier"],
                    "headLiftM": t["headLiftM"], "aboveSourceM": round(pt[2] - z_src, 2), "chain": [k + 1, len(chain)], "pipes": [pid],
                    "powerMW": float(ctx.gd["buildings"][t["class"]].get("powerConsumption") or 0), **kw})
    return out


def valve(f, x, y, z, pid, limit, why, tier, **kw):
    """A valve on pipe pid limiting its flow to `limit` m3/min (a make-up that could give more than the need)."""
    n = {"kind": "valve", "class": "Build_Valve_C", "x": x, "y": y, "z": z, "yaw": 0, "tier": tier, "pipes": [pid], "limit": round(limit, 3),
         "note": why, **kw}
    f["fluidNodes"].append(n)
    return n


# ---------------------------------------------------------------- networks and the head check (G2)
def on_line(pt, pts, tol=0.05):
    """pt lies on the polyline pts."""
    for a, b in zip(pts, pts[1:]):
        ab = [b[i] - a[i] for i in range(3)]
        L2 = sum(v * v for v in ab)
        if L2 < 1e-12:
            continue
        t = max(0.0, min(1.0, sum((pt[i] - a[i]) * ab[i] for i in range(3)) / L2))
        if math.dist(pt, [a[i] + t * ab[i] for i in range(3)]) < tol:
            return True
    return False


def pipe_networks(f):
    """Pipe networks: pipes joined where an end of one lies on another (ends, junctions, pumps, valves); [set(pipe ids)].
    A port joins the hand-routed feed and the blueprint's intake pipe at the slab edge (they share the point)."""
    pipes = f["pipes"]
    parent = {p["id"]: p["id"] for p in pipes}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a
    for i, a in enumerate(pipes):
        for b in pipes[i + 1:]:
            if any(on_line(e, b["points"]) for e in (a["points"][0], a["points"][-1])) or any(on_line(e, a["points"]) for e in (b["points"][0], b["points"][-1])):
                parent[find(a["id"])] = find(b["id"])
    nets = defaultdict(set)
    for p in pipes:
        nets[find(p["id"])].add(p["id"])
    return list(nets.values())


def head_check(f, nets=None, head0=EXTRACTOR_HEAD):
    """Every pipe network's head: from its lowest source connector (machine and extractor outputs; else its lowest point)
    the source gives head0; every pump must stand on one of its pipes within the head that reaches it (the source's, then
    the pumps below it), and the highest point of the network must be within the last head. Returns the failures."""
    fails = []
    pip = {p["id"]: p for p in f["pipes"]}
    nets = nets if nets is not None else pipe_networks(f)
    pumps = [n for n in f.get("fluidNodes", []) if n.get("kind") == "pump"]
    for net in nets:
        pts = [pt for pid in net for pt in pip[pid]["points"]]
        ends = [e for pid in net for e in (pip[pid]["points"][0], pip[pid]["points"][-1])]
        src = [p["z"] for m in f["machines"] for p in m.get("pipeOut", []) if any(math.dist((p["face"][0], p["face"][1], p["z"]), e) < 0.05 for e in ends)]
        lo = min(src) if src else min(pt[2] for pt in pts)
        top = max(pt[2] for pt in pts)
        mine = sorted([n for n in pumps if set(n.get("pipes", [])) & net], key=lambda n: n["z"])
        reach, last = lo + head0, "the source"
        name = f"pipes {sorted(net)[0]}.."
        for n in mine:
            pt = (n["x"], n["y"], n["z"])
            if not any(on_line(pt, pip[pid]["points"]) for pid in n["pipes"] if pid in pip):
                fails.append(f"pump {n.get('id', '')} at ({n['x']:g}, {n['y']:g}, {n['z']:g}) is not on its pipe {', '.join(n['pipes'])}")
            if n["z"] > reach + 1e-6:
                fails.append(f"{name}: pump {n.get('id', '')} {n['z'] - lo:.1f} m above the source stands above the head of {last} "
                             f"({reach - lo:.1f} m): no fluid reaches it")
            else:
                reach, last = max(reach, n["z"] + float(n.get("headLiftM") or 0)), f"pump {n.get('id', '')}"
        if top > reach + 1e-6:
            fails.append(f"{name}: a {top - lo:.1f} m rise above the source" + (" with no pump" if not mine else f": the pumps reach {reach - lo:.1f} m"))
    return fails
