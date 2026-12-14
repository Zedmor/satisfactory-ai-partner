"""Layout engine for the industrial planning pipeline (IPP).
Usage: python3 -I layout.py <plan.json> <spec.json> <layout.json> [--designer mk1|mk2|mk3]

Turns an MRP plan (plan.py) and a planner's spec (floor assignment, building length) into a complete multi-floor
factory layout, then runs a walkability check on every floor. Every element is included: floor slabs with lift
passthroughs, perimeter walls with doors and belt openings, an exterior stair tower (catwalk stairs, 4 m rise per
flight), header columns (one per material stream) with risers, machine rows, overhead manifold lanes (splitters,
mergers, connectors, drop lifts), feeders, intake and dispatch belts, power poles and lines, and signs.

Coordinates are in metres. The origin is the building's south-west corner at L1 floor level: X runs east (length),
Y north (width), Z up. Element z values are local to their floor (ffl = finished floor level).
Composite blueprints: the Blueprint Designer limits each blueprint to 32/40/48 m cubes (Mk1/Mk2/Mk3). Each floor is cut
into tiles on that grid: no machine, lift or row band straddles a cut, and belts that cross a cut are split with a 2 m gap.
Each gap is listed as a coupling, which the player (or the builder mod) bridges after placing both tiles. Risers are split
at the slab, and the upper part starts at a lift floor hole.
Archetypes (spec "archetype"):
  hall     one distribution header on the west feeds every row; rows run the full building length (fewest machines per m2).
  modular  module-first: each tile column has its own local header, and rows stay inside one tile column. Streams reach a
           module through a standard trunk: fixed slots along the south strip, 2 m above the bus level. Only trunk lines
           cross tile cuts, so couplings happen at standard interfaces, and identical row modules can be calibrated once and reused.
Walkability by design: every manifold and feeder runs overhead (lowest lane at +4 m, 3 m clear headroom). Only
machines, drop lifts, risers, poles and walls stand on the floor.
"""
import json, math, sys
from collections import defaultdict, deque

BAY = 8.0
PERIM = 4.0          # clear walkway inside the perimeter walls
END = 6.0            # clear walkway at the east end of the rows
COL_PITCH = 3.0      # header column pitch (one material stream per column): lane lifts stand 1 m east of their bus; 3 m keeps 0.4 m to the next bus
BRANCH_DX = 2.0      # pass-through branch: the riser to the next floor stands 2 m east of its column (the column then gets a 4 m pitch)
RACK_Y = 2.0         # risers stand in a rack along the south wall, inside the header
LANE_Z0 = 4.0        # lowest overhead lane (belt) height above the floor
LANE_DY = 2.0        # lanes are stepped: each further lane is 2 m further out...
LANE_DZ = 2.0        # ...and 2 m higher, so connectors to the machines pass over the lower lanes
PORT_Z = 1.0         # machine port height
MAX_IN_LANES, MAX_OUT_LANES = 4, 3
STAIR_X0, STAIR_W, STAIR_Y0, STAIR_D, FLIGHT = -8.0, 8.0, 8.0, 12.0, 4.0  # exterior tower on the west wall
LIFT = 2.0           # lift footprint (m)
POLE = 0.6
PLAYER_R, REACH, CELL = 0.4, 2.5, 0.5
GROUND_CLEAR = 2.5     # a run lower than this blocks the walk (process blocks: ground belts and pipes)
DESIGNER = {"mk1": 32.0, "mk2": 40.0, "mk3": 48.0}
COUPLING_GAP = 1.0   # each side of a cut

# Drop-lift positions relative to the machine centre at yaw 0 (the lift that connects a port to its manifold), in metres.
# Measured from community blueprints where lifts are attached directly to the ports (tools/bp-lab: SCIM #2654 smelter,
# constructor and assembler; #2475 manufacturer; #10327 foundry inputs and output connector). Manufacturer Input1/3 are estimated
# (#2475 shows Input0 at y -10.75 and Input2 at -11.75; -11 is within 0.75 m).
PORTS = {
    "Smelter": {"in": [(0, -6)], "out": [(0, 5)]},
    "Constructor": {"in": [(0, -6)], "out": [(0, 6)]},
    "Assembler": {"in": [(2, -9), (-2, -9)], "out": [(0, 8)]},
    "Foundry": {"in": [(2, -6), (-2, -6)], "out": [(-2, 5)]},   # output: #10327 Output2 connector at (-2, +2), lift 3 m beyond
    "Manufacturer": {"in": [(6, -11), (2, -11), (-2, -11), (-6, -11)], "out": [(0, 10)]},
}
TIERS = [(60, "Mk1"), (120, "Mk2"), (270, "Mk3"), (480, "Mk4"), (780, "Mk5"), (1200, "Mk6")]


def block_route_reason(plan):
    """Why a plan cannot be a hall: halls (this file and optimize.py) carry one product per step on belts, between
    machines with measured ports. A plan with a fluid stream (an input, a product or a by-product) or a machine outside
    PORTS needs the block route (block.py, an open-air standard block). None when a hall can take it."""
    fl = sorted({g["item"] for s in plan["steps"] for g in s["inputs"] if g.get("fluid")}
                | {p["item"] for s in plan["steps"] for p in s.get("products", []) if p.get("fluid")})
    mach = sorted({s["machine"] for s in plan["steps"] if s["machine"] not in PORTS})
    multi = sorted({s["item"] for s in plan["steps"] if len(s.get("products", [])) > 1})
    why = []
    if fl:
        why.append("fluid streams " + ", ".join(fl))
    if mach:
        why.append("machines without hall port data " + ", ".join(mach))
    if multi and not why:
        why.append("multi-product steps " + ", ".join(multi))
    return ("needs the block route (" + "; ".join(why) + "): halls take solid, one-product steps only") if why else None


def tier(rate):
    for cap, name in TIERS:
        if rate <= cap + 1e-6:
            return name
    return "Mk6+"


def ceil_to(v, m):
    return math.ceil(v / m - 1e-9) * m


_RECIPE_PATHS = None


def recipe_path(machine, cls, issues=None):
    """The recipe's asset path from recipe-paths.json (recipepaths.mjs: the save, the templates and the references table).
    The folder is often not the machine (Alclad Aluminum Sheet: Constructor, Aluminum Ingot and Steel Ingot: Smelter,
    Alumina Solution: OilRefinery). A recipe missing from the table falls back to the folder inferred from the machine
    (right for Smelter/Recipe_IngotIron and Constructor/Recipe_IronPlate), with a warning in issues."""
    global _RECIPE_PATHS
    if _RECIPE_PATHS is None:
        import os
        p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recipe-paths.json")
        _RECIPE_PATHS = json.load(open(p)) if os.path.exists(p) else {}
    if cls in _RECIPE_PATHS:
        return _RECIPE_PATHS[cls]
    base = cls[:-2] if cls.endswith("_C") else cls
    folder = {"Refinery": "OilRefinery", "Particle Accelerator": "HadronCollider", "Quantum Encoder": "QuantumEncoder"}.get(machine, machine)
    if issues is not None:
        w = f"recipe path: {cls} is not in recipe-paths.json; folder inferred from the machine ({folder}): check it (node recipepaths.mjs --save <file.sav>)"
        if w not in issues:
            issues.append(w)
    return f"/Game/FactoryGame/Recipes/{folder}/{base}.{cls}"


def build(plan, spec, designer="mk3", walk=True):
    reason = block_route_reason(plan)
    if reason:
        raise ValueError(reason)
    S = DESIGNER[designer]
    CUTS = [S * k for k in range(1, 200)]
    steps = {s["item"]: s for s in plan["steps"]}
    issues = []
    fspecs = [{"name": f["name"], "steps": list(f["steps"])} for f in spec["floors"]]
    floor_of = {}
    for fi, f in enumerate(fspecs):
        for it in list(f["steps"]):
            if it not in steps:
                issues.append(f"unknown step '{it}' on floor {fi + 1}")
                f["steps"].remove(it)
            elif it in floor_of:
                issues.append(f"'{it}' assigned twice; kept on L{floor_of[it] + 1}")
                f["steps"].remove(it)
            else:
                floor_of[it] = fi
    for it in steps:
        if it not in floor_of:
            issues.append(f"'{it}' was not assigned; placed on the top floor")
            floor_of[it] = len(fspecs) - 1
            fspecs[-1]["steps"].append(it)
    nF = len(fspecs)
    fid = lambda i: f"L{i + 1}"
    L = spec["lengthBays"] * BAY
    C = spec.get("coreBays", 1) * BAY
    aisle = spec.get("aisleM", 2)
    mgap = spec.get("machineGapM", 2)
    product = plan["target"]

    # ---------------- flows and streams ----------------
    flows = []
    for s in plan["steps"]:
        for inp in s["inputs"]:
            flows.append({"from": ("RAW:" + inp["item"]) if inp["raw"] else inp["item"], "to": s["item"], "item": inp["item"], "rate": inp["perMin"]})
    flows.append({"from": product, "to": "OUT", "item": product, "rate": plan["ratePerMin"]})
    consumed = {i["item"] for s in plan["steps"] for i in s["inputs"]}
    for s in plan["steps"]:   # by-products and calibration outputs nobody consumes: dispatched like the product (to a sink)
        if s["item"] != product and s["item"] not in consumed:
            flows.append({"from": s["item"], "to": "OUT", "item": s["item"], "rate": s["ratePerMin"]})
    sinks = {f["item"] for f in flows if f["to"] == "OUT"}
    order = sorted({f["item"] for f in flows}, key=lambda it: (steps[it]["level"] if it in steps else 0, it))
    streams, seq, seen_p = [], defaultdict(int), set()
    for it in order:
        raw = it not in steps
        src = 0 if raw else floor_of[it]
        per_floor = defaultdict(float)
        for f in flows:
            if f["item"] == it:
                per_floor[0 if f["to"] == "OUT" else floor_of[f["to"]]] += f["rate"]
        lo, hi = min([src, *per_floor]), max([src, *per_floor])
        if raw:
            seq["R"] += 1; sid, kind = f"R-{seq['R']:02d}", "raw"
        elif it in sinks:
            seq["P"] += 1; sid, kind = ("P-01" if it == product else f"P-{seq['P'] + (0 if product in seen_p else 1):02d}"), "product"
            seen_p.add(it)
        else:
            seq[src] += 1; sid = f"S-{src + 1}{seq[src]:02d}"; kind = "internal" if lo == hi else "riser"
        segs = []
        for b in range(lo, hi):
            if src <= b:
                r = sum(v for fl, v in per_floor.items() if fl > b)
                if r > 1e-9:
                    segs.append({"from": b, "to": b + 1, "dir": "up", "rate": round(r, 2), "tier": tier(r)})
            else:
                r = sum(v for fl, v in per_floor.items() if fl <= b)
                if r > 1e-9:
                    segs.append({"from": b + 1, "to": b, "dir": "down", "rate": round(r, 2), "tier": tier(r)})
        if kind != "product" and any(s["dir"] == "down" for s in segs):
            issues.append(f"backflow: {it} ({sid}) is made on {fid(src)} but used on a lower floor")
        total = sum(per_floor.values())
        streams.append({"id": sid, "item": it, "kind": kind, "rate": round(total, 2), "tier": tier(total), "source": src,
                        "span": [lo, hi], "perFloor": {fid(k): round(v, 2) for k, v in sorted(per_floor.items())}, "segments": segs})
    by_item = {s["item"]: s for s in streams}
    for f in flows:
        f["stream"] = by_item[f["item"]]["id"]

    # Header columns: interval colouring over the floors each stream touches.
    cols = []  # list of lists of spans
    for s in sorted(streams, key=lambda s: (s["span"][0], -s["span"][1], s["id"])):
        for k, used in enumerate(cols):
            if all(s["span"][1] < a or s["span"][0] > b for a, b in used):
                used.append(tuple(s["span"])); s["column"] = k; break
        else:
            cols.append([tuple(s["span"])]); s["column"] = len(cols) - 1
    # Riser branches: a floor that uses an up-going stream AND passes it further up needs a splitter on its bus.
    # The riser to the next floor then stands BRANCH_DX east of the column (fed by the splitter's side output).
    # Floors that only pass a stream through get one continuous lift (no bus).
    for s in streams:
        up = sorted(g["from"] for g in s["segments"] if g["dir"] == "up")
        hi = max([g["to"] for g in s["segments"] if g["dir"] == "up"] + [s["source"]])
        use = {int(k[1:]) - 1 for k in s["perFloor"]}
        s["branch"] = [b for b in up if b in use and (b > s["source"] or s["kind"] == "raw") and b < hi]
    wide = [any(s.get("branch") for s in streams if s["column"] == k) for k in range(len(cols))]
    cxs, x = [], C + 1.5
    while len(cxs) < len(cols):
        k = len(cxs)
        x_hi = x + (BRANCH_DX + 1.5 if wide[k] else 1.5)
        if all(c <= x - 1.5 or c >= x_hi for c in CUTS):
            cxs.append(x)
            x += COL_PITCH + (1.0 if wide[k] else 0.0)
        else:
            x += 0.5
    H = ceil_to(cxs[-1] + 3 + (1.0 if wide and wide[-1] else 0.0) - C, BAY) if cxs else BAY
    x0 = C + H
    for s in streams:
        s["x"] = cxs[s["column"]]
    # riser positions per up segment (from floor b) and the rack nodes each floor needs before its first row
    rack_need = defaultdict(float)
    for s in streams:
        s["riserPos"] = {}
        pos = (s["x"], RACK_Y)
        for b in sorted(g["from"] for g in s["segments"] if g["dir"] == "up"):
            arrived_off = pos[0] != s["x"]
            if b in s["branch"]:
                yb = pos[1] + (3.0 if arrived_off else 1.0)          # merger at the arrival (offset) then 1 m of belt, or straight off the riser
                rack_need[b] = max(rack_need[b], yb + 2.0)
                pos = (s["x"] + BRANCH_DX, yb)
            elif arrived_off and b != s["source"]:
                rack_need[b] = max(rack_need[b], pos[1] + 2.0)        # pure pass-through at an offset: the lift stands on the floor
            s["riserPos"][b] = list(pos)
        last = max(s["riserPos"]) if s["riserPos"] else None
        if last is not None and s["riserPos"][last][0] != s["x"]:
            top = last + 1                                             # arrival floor at an offset: merger on the bus
            rack_need[top] = max(rack_need[top], s["riserPos"][last][1] + 2.0)
    archetype = spec.get("archetype", "hall")
    msize = int(spec.get("moduleSize", 0) or 0)   # standard row modules: one module of up to msize machines per row
    cap = L - END - x0
    pitch = lambda s: ceil_to(s["footprint"][0] + mgap, 2)
    widest = max(pitch(s) for s in plan["steps"])
    if cap < widest:
        need = ceil_to(x0 + END + widest, BAY)
        issues.append(f"building length {L:.0f} m too short for one {widest:.0f} m machine row; extended to {need:.0f} m")
        L = need; cap = L - END - x0

    # ---------------- rows ----------------
    TRUNK_Y0, TRUNK_DY, TRUNK_TAP = RACK_Y + 2.5, 3.0, 1.0   # tap lift on the splitter side connector (no 0.25 m stub)
    floors = []
    for fi, fs in enumerate(fspecs):

        def place(cursor, n, p, w):
            """Machine centres from cursor at pitch p; a machine whose body would straddle a tile cut moves past it."""
            xs = []
            for _ in range(n):
                b0 = cursor + (p - w) / 2
                for c in CUTS:
                    if b0 - 0.5 < c < b0 + w + 0.5:
                        cursor = c + 0.5 - (p - w) / 2
                        break
                xs.append(cursor + p / 2); cursor += p
            return xs, cursor

        def regions_for(hc):
            if archetype != "modular":
                return [{"tc": 0, "xa": x0, "xb": L - END}]
            regs = []
            ntc = math.ceil(L / S - 1e-9)
            for tc in range(ntc):
                xa = x0 if tc == 0 else tc * S + hc
                xb = min((tc + 1) * S - 2.0, L - END) if tc < ntc - 1 else L - END
                if xb - xa >= widest:
                    regs.append({"tc": tc, "xa": xa, "xb": xb})
            return regs or [{"tc": 0, "xa": x0, "xb": L - END}]

        hc = 3.0 + 3 * COL_PITCH + 1.0
        order_steps = list(fs["steps"])
        orders = [order_steps]
        if archetype != "modular":
            # Row order candidates: the planner's, consumers-first and producers-first (stable). Every header bus must flow
            # one way, so the order with no interleaved stream wins, then the shallower floor.
            cons = {it: {c for c in order_steps if c != it and any(i["item"] == it for i in steps[c]["inputs"])} for it in order_steps}
            prod = {it: {p for p in order_steps if p != it and any(i["item"] == p for i in steps[it]["inputs"])} for it in order_steps}
            for dep in (cons, prod):
                left, placed = list(order_steps), []
                while left:
                    pick = next((it for it in left if dep[it] <= set(placed)), left[0])
                    placed.append(pick); left.remove(pick)
                if placed not in orders:
                    orders.append(placed)
        rack_src = {s["id"] for s in streams if any(g["to"] == fi for g in s["segments"]) or (s["kind"] == "raw" and fi == 0)}
        rack_dst = {s["id"] for s in streams if any(g["from"] == fi for g in s["segments"]) or (s["kind"] == "product" and fi == 0 and s["source"] == 0)}

        def interleaved(rows):
            """Streams whose sources and destinations on this floor lie on both sides of each other (no one-way bus)."""
            src, dst = defaultdict(list), defaultdict(list)
            for r in rows:
                yi, yo = r["y0"] + 2.5 + LANE_DY * r["jin"], None
                yo = yi + max(steps[sg["item"]]["footprint"][1] for sg in r["segs"])
                for sg in r["segs"]:
                    for k, inp in enumerate(steps[sg["item"]]["inputs"]):
                        dst[by_item[inp["item"]]["id"]].append(yi - 3.5 - LANE_DY * (sg["laneBase"] + k))
                    src[by_item[sg["item"]]["id"]].append(yo + 3 + LANE_DY * sg["outLane"])
            for sid in rack_src:
                src[sid].append(RACK_Y)
            for sid in rack_dst:
                dst[sid].append(RACK_Y)
            return sorted(sid for sid in set(src) & set(dst) if not (max(src[sid]) <= min(dst[sid]) or min(src[sid]) >= max(dst[sid])))
        if archetype == "modular":
            # cell formation: chain order, so each consumer follows its producer on this floor (depth-first over internal flows)
            here = set(order_steps)
            succ = {it: [c for c in order_steps if any(i["item"] == it for i in steps[c]["inputs"])] for it in order_steps}
            has_pred = {c for it in order_steps for c in succ[it]}
            seen, chain = set(), []
            def dfs(it):
                if it in seen:
                    return
                seen.add(it); chain.append(it)
                for c in succ[it]:
                    if all(i["item"] not in here or i["item"] in seen for i in steps[c]["inputs"]):
                        dfs(c)
            for it in [x for x in order_steps if x not in has_pred] + order_steps:
                dfs(it)
            order_steps = chain
        best_pack, n_issues = None, len(issues)
        for order_steps, fill_mode in [(o, m) for o in orders for m in (False, True)]:   # fill mode: fill each row to the end
            del issues[n_issues:]
            for _attempt in range(5):
                regions = regions_for(hc)
                load = [0.0] * len(regions)
                total = sum(6.5 + 2 * len(steps[it]["inputs"]) + steps[it]["footprint"][1] + aisle for it in order_steps for _ in range(1))
                est_rows = {it: math.ceil(steps[it]["machines"] / max(1, int((regions[0]["xb"] - regions[0]["xa"]) // pitch(steps[it])))) for it in order_steps}
                target = sum((6.5 + 2 * len(steps[it]["inputs"]) + steps[it]["footprint"][1] + aisle) * est_rows[it] for it in order_steps) / len(regions)
                fill = 0
                rows, cur = [], None
                for it in order_steps:
                    s = steps[it]
                    p, nin, left, w = pitch(s), len(s["inputs"]), s["machines"], s["footprint"][0]
                    if s["machine"] not in PORTS and _attempt == 0:
                        issues.append(f"no port data for {s['machine']}; using a single centred port")
                    first = 0
                    while left > 0:
                        got = None
                        if cur is not None and msize == 0 and cur["jin"] + nin <= MAX_IN_LANES and cur["jout"] + 1 <= MAX_OUT_LANES:
                            for n_try in (range(left, 0, -1) if fill_mode else [left]):   # fill mode: as many as fit in the rest of the row
                                xs, endc = place(cur["cursor"] + 2, n_try, p, w)
                                if endc <= cur["xb"]:
                                    got = xs, endc; break
                        if got is None:
                            if archetype == "modular" and spec.get("fill") == "chain":   # fill tile columns west to east (cell formation)
                                while fill < len(regions) - 1 and load[fill] >= target - 1e-6:
                                    fill += 1
                                k = fill
                            else:
                                k = min(range(len(regions)), key=lambda k: load[k])
                            reg = regions[k]
                            cur = {"segs": [], "cursor": reg["xa"], "jin": 0, "jout": 0, "tc": reg["tc"], "xa": reg["xa"], "xb": reg["xb"], "region": k}; rows.append(cur)
                            load[k] += 6.5 + 2 * nin + s["footprint"][1] + aisle
                            for n in range(min(left, msize) if msize else left, 0, -1):
                                xs, endc = place(reg["xa"], n, p, w)
                                if endc <= reg["xb"]:
                                    got = xs, endc; break
                            if got is None:
                                issues.append(f"{it}: one machine does not fit in a row"); xs, endc = place(reg["xa"], 1, p, w); got = xs, endc
                        xs, endc = got
                        n = len(xs)
                        cur["segs"].append({"item": it, "n": n, "pitch": p, "xs": xs, "x0": xs[0] - p / 2, "x1": xs[-1] + p / 2, "laneBase": cur["jin"], "outLane": cur["jout"], "first": first})
                        cur["cursor"] = endc; cur["jin"] += nin; cur["jout"] += 1
                        left -= n; first += n
                # streams active per tile column (modular: local header columns and trunk slots)
                act = defaultdict(set)
                for r in rows:
                    for sg in r["segs"]:
                        for i in steps[sg["item"]]["inputs"]:
                            act[r["tc"]].add(by_item[i["item"]]["id"])
                        act[r["tc"]].add(by_item[sg["item"]]["id"])
                need = max([len(v) for tc, v in act.items() if tc > 0] + [0])
                if archetype != "modular" or 3.0 + need * COL_PITCH + 1.0 <= hc + 1e-6:
                    break
                hc = 3.0 + need * COL_PITCH + 1.0
            trunk_ids = sorted({sid for tc, v in act.items() if tc > 0 for sid in v})
            # standard trunk slots: the same offsets at the south edge of every tile row
            ystart = max(PERIM, TRUNK_Y0 + TRUNK_DY * (len(trunk_ids) - 1) + TRUNK_TAP + 1.5) if trunk_ids else PERIM
            ystart = max(ystart, rack_need[fi])
            ycur = defaultdict(lambda: ystart)
            for ri, r in enumerate(rows):
                y = ycur[r["region"]]
                lmax = max(steps[sg["item"]]["footprint"][1] for sg in r["segs"])
                band = 2.5 + LANE_DY * r["jin"] + lmax + 2 + LANE_DY * r["jout"]
                c = next((c for c in CUTS if y < c < y + band), None)
                if c is not None:
                    if band <= S - (ystart if r["tc"] > 0 else 0):
                        y = c + (ystart if r["tc"] > 0 else 0)  # the whole band moves into the next tile (after its trunk strip)
                    else:
                        lead = ystart if r["tc"] > 0 else 0
                        issues.append(f"L{fi + 1} row {ri + 1}: band {band:.1f} m" + (f" plus the {lead:.1f} m trunk strip" if lead else "") + f" is deeper than a {S:.0f} m tile; its connectors cross a cut")
                r["tr"] = int(y // S)
                r["y0"] = y
                r["yfIn"] = y + 2.5 + LANE_DY * r["jin"]
                r["yfOut"] = r["yfIn"] + lmax
                r["y1"] = r["yfOut"] + 2 + LANE_DY * r["jout"]
                ycur[r["region"]] = r["y1"] + aisle
            depth = max([r["y1"] for r in rows] + [ystart]) + PERIM
            bad = interleaved(rows) if archetype != "modular" else []
            pack = ((len(bad), depth), hc, regions, rows, act, trunk_ids, ystart, list(issues[n_issues:]), order_steps, depth)
            if best_pack is None or pack[0] < best_pack[0]:
                best_pack = pack
        _, hc, regions, rows, act, trunk_ids, ystart, extra, order_steps, depth = best_pack
        del issues[n_issues:]; issues.extend(extra)
        tiles_act = defaultdict(set)
        for r in rows:
            if r["tc"] > 0:
                for sg in r["segs"]:
                    for i in steps[sg["item"]]["inputs"]:
                        tiles_act[(r["tc"], r["tr"])].add(by_item[i["item"]]["id"])
                    tiles_act[(r["tc"], r["tr"])].add(by_item[sg["item"]]["id"])
        trunk = {sid: {"slot": k, "rows": sorted({tr for (tc, tr), v in tiles_act.items() if sid in v})} for k, sid in enumerate(trunk_ids)}
        local_cols = {f"{tc}:{tr}:{sid}": tc * S + 3.0 + k * COL_PITCH for (tc, tr), v in tiles_act.items() for k, sid in enumerate(sorted(v))}
        jmax = max([r["jin"] for r in rows] + [r["jout"] for r in rows] + [1])
        zbus = LANE_Z0 + LANE_DZ * jmax
        hmax = max([steps[it]["footprint"][2] for it in fs["steps"]] + [4])
        ztrunk = zbus + LANE_DZ if trunk_ids else None
        height = max(ceil_to(hmax + 3, 4), ceil_to((ztrunk or zbus) + 3, 4))
        floors.append({"id": fid(fi), "index": fi, "name": fs["name"], "steps": fs["steps"], "rowOrder": order_steps, "rows": rows, "depth": depth, "zBus": zbus, "zTrunk": ztrunk,
                       "height": height, "trunk": trunk, "localCols": local_cols, "localHeaderM": hc if archetype == "modular" else None})
    W = max(ceil_to(max(f["depth"] for f in floors), BAY), 3 * BAY, ceil_to(STAIR_Y0 + STAIR_D + BAY, BAY))
    z = 0.0
    for f in floors:
        f["ffl"] = z; z += f["height"]
    roof = z

    # ---------------- per-floor elements ----------------
    for f in floors:
        fi = f["index"]
        mach, nodes, belts, lifts, risers, poles, plines, signs, zones, openings = [], [], [], [], [], [], [], [], [], []
        tagseq = defaultdict(int)
        prev_h = {}                      # header distribution poles (core, west of the header): PR -> H01 -> H02 ..., one per row
        lane_taps = defaultdict(list)    # stream id -> [(y, lane z, kind)]
        for ri, r in enumerate(f["rows"]):
            row_m = []
            for sg in r["segs"]:
                s = steps[sg["item"]]
                w, l, h = s["footprint"]
                pts = PORTS.get(s["machine"], {"in": [(0, -l / 2 - 1)] * len(s["inputs"]), "out": [(0, l / 2 + 1)]})
                seg_m = []
                for i in range(sg["n"]):
                    tagseq[s["tag"]] += 1
                    cx, cy = sg["xs"][i], r["yfIn"] + l / 2
                    m = {"tag": f"{s['tag']}-{fi + 1}{tagseq[s['tag']]:02d}", "class": s["machineClass"], "machine": s["machine"], "item": s["item"],
                         "recipe": s["recipeClass"], "recipePath": recipe_path(s["machine"], s["recipeClass"], issues), "clock": s["clock"],
                         "x": cx, "y": cy, "z": 0.0, "yaw": 0, "w": w, "l": l, "h": h, "row": ri + 1,
                         "powerMW": round(s["powerMW"] / s["machines"], 2),
                         "in": [{"x": cx + px, "y": cy + py, "item": s["inputs"][k]["item"]} for k, (px, py) in enumerate(pts["in"][:len(s["inputs"])])],
                         "out": [{"x": cx + px, "y": cy + py, "item": s["item"]} for px, py in pts["out"][:1]]}
                    seg_m.append(m)
                mach += seg_m; row_m += seg_m
                sg["tags"] = [m["tag"] for m in seg_m]
                # input lanes (stepped overhead manifolds)
                for k, inp in enumerate(s["inputs"]):
                    j = sg["laneBase"] + k
                    ly, lz = r["yfIn"] - 3.5 - LANE_DY * j, LANE_Z0 + LANE_DZ * j
                    st = by_item[inp["item"]]
                    rate = inp["perMin"] * sg["n"] / s["machines"]
                    lane_id = f"{f['id']}-R{ri + 1}-IN{j}"
                    xs = [m["in"][k]["x"] for m in seg_m]
                    fx = f["localCols"].get(f"{r['tc']}:{r['tr']}:{st['id']}", st["x"])
                    belts.append({"id": lane_id, "kind": "lane-in", "item": inp["item"], "stream": st["id"], "rate": round(rate, 2), "tier": tier(rate),
                                  "points": [[fx, ly, f["zBus"]], [fx + 1, ly, f["zBus"]], [fx + 1, ly, lz], [max(xs), ly, lz]]})
                    lane_taps[(st["id"], r["tc"], r["tr"])].append((ly, "tap"))
                    for m in seg_m:
                        port = m["in"][k]
                        nodes.append({"kind": "splitter", "x": port["x"], "y": ly, "z": lz, "lane": lane_id, "machine": m["tag"], "port": k})
                        belts.append({"id": f"{lane_id}-{m['tag']}", "kind": "connector", "item": inp["item"], "stream": st["id"], "rate": round(inp["perMin"] / s["machinesExact"] * s["clock"] / s["clock"] * s["machinesExact"] / s["machines"], 2), "tier": tier(rate),
                                      "points": [[port["x"], ly, lz], [port["x"], port["y"], lz]]})
                        lifts.append({"kind": "drop", "x": port["x"], "y": port["y"], "z0": PORT_Z, "z1": lz, "dir": "down", "tier": tier(rate), "machine": m["tag"], "port": k, "item": inp["item"]})
                # output lane
                j = sg["outLane"]
                ly, lz = r["yfOut"] + 3 + LANE_DY * j, LANE_Z0 + LANE_DZ * j
                st = by_item[s["item"]]
                rate = s["ratePerMin"] * sg["n"] / s["machines"]
                lane_id = f"{f['id']}-R{ri + 1}-OUT{j}"
                xs = [m["out"][0]["x"] for m in seg_m]
                fx = f["localCols"].get(f"{r['tc']}:{r['tr']}:{st['id']}", st["x"])
                belts.append({"id": lane_id, "kind": "lane-out", "item": s["item"], "stream": st["id"], "rate": round(rate, 2), "tier": tier(rate),
                              "points": [[max(xs), ly, lz], [fx + 1, ly, lz], [fx + 1, ly, f["zBus"]], [fx, ly, f["zBus"]]]})
                lane_taps[(st["id"], r["tc"], r["tr"])].append((ly, "join"))
                for m in seg_m:
                    port = m["out"][0]
                    nodes.append({"kind": "merger", "x": port["x"], "y": ly, "z": lz, "lane": lane_id, "machine": m["tag"], "port": 0})
                    lifts.append({"kind": "rise", "x": port["x"], "y": port["y"], "z0": PORT_Z, "z1": lz, "dir": "up", "tier": tier(rate / sg["n"]), "machine": m["tag"], "port": 0, "item": s["item"]})
                    belts.append({"id": f"{lane_id}-{m['tag']}", "kind": "connector", "item": s["item"], "stream": st["id"], "rate": round(rate / sg["n"], 2), "tier": tier(rate / sg["n"]),
                                  "points": [[port["x"], port["y"], lz], [port["x"], ly, lz]]})
                signs.append({"x": r["xa"] - 0.5, "y": (r["yfIn"] + r["yfOut"]) / 2, "z": 3.0, "yaw": 270, "text": f"{sg['tags'][0]}..{sg['tags'][-1][-3:]}" if sg["n"] > 1 else sg["tags"][0],
                              "label": f"{s['item'].upper()} {round(rate)}/MIN"})
                zones.append({"kind": "process", "label": f"{s['item']} | {sg['n']}x {s['machine']} @ {s['clock'] * 100:.0f}%", "x0": sg["x0"], "x1": sg["x1"], "y0": r["y0"], "y1": r["y1"], "row": ri + 1})
            # power: one pole per two machines, on the output side between the rise lifts, chained along the row.
            # Each row hangs off its own header distribution pole, so no Mk1 pole exceeds 4 connections.
            # hall: one chain in the core. modular: one chain per tile column (1.5 m inside its west cut), and each chain's
            # first pole hangs off the previous chain's first pole (at most 4 connections each)
            hx = C - 1.0 if r["tc"] == 0 else r["tc"] * S + 1.5
            hp = {"id": f"{f['id']}-H{ri + 1:02d}", "x": hx, "y": r["yfOut"] + 1, "z": 0.0, "header": True}
            poles.append(hp)
            chain = prev_h.get(r["tc"])
            if chain is None:
                firsts = [v[0] for k, v in sorted(prev_h.items()) if k < r["tc"]]
                plines.append([firsts[-1] if firsts else f"{f['id']}-PR", hp["id"]])
                prev_h[r["tc"]] = [hp["id"], hp["id"]]
            else:
                plines.append([chain[1], hp["id"]]); chain[1] = hp["id"]
            prev = hp["id"]
            for i in range(0, len(row_m), 2):
                grp = row_m[i:i + 2]
                px = (grp[0]["x"] + grp[-1]["x"]) / 2 + (grp[0]["w"] / 2 + 1 if len(grp) == 1 else 0)
                for c in CUTS:
                    if abs(px - c) < 1.0:
                        px = c - 1.0 if px < c else c + 1.0
                pole = {"id": f"{f['id']}-P{len(poles) + 1:02d}", "x": px, "y": r["yfOut"] + 1, "z": 0.0}
                poles.append(pole)
                for m in grp:
                    plines.append([pole["id"], m["tag"]])
                plines.append([prev, pole["id"]])
                prev = pole["id"]
        # power riser pole in the header next to the riser rack
        poles.insert(0, {"id": f"{f['id']}-PR", "x": C + 0.75, "y": RACK_Y + 3, "z": 0.0, "riser": True})
        if fi > 0:
            plines.append([f"L{fi}-PR", f"{f['id']}-PR"])

        # header buses (one N-S belt per stream column on this floor) and risers
        for s in streams:
            if not (s["span"][0] <= fi <= s["span"][1]):
                continue
            pts = [p for (sid, tc, tr), v in lane_taps.items() if sid == s["id"] and tc == 0 for p in v]
            east = defaultdict(list)   # tile row -> [(tc, taps/joins)]
            for (sid, tc, tr), v in lane_taps.items():
                if sid == s["id"] and tc > 0:
                    east[tr].append((tc, v))
            trunk_dir = {}
            for tr, cols_v in east.items():
                trunk_dir[tr] = sum(1 for _, v in cols_v for _, k in v if k == "tap") >= sum(1 for _, v in cols_v for _, k in v if k == "join")
                pts.append((tr * S + TRUNK_Y0 + TRUNK_DY * f["trunk"][s["id"]]["slot"], "tap" if trunk_dir[tr] else "join"))
            here = [g for g in s["segments"] if fi in (g["from"], g["to"])]
            X, zb_ = s["x"], f["zBus"]
            up_out = s["riserPos"].get(fi)          # riser to the floor above starts here (up streams)
            up_in = s["riserPos"].get(fi - 1)       # riser from the floor below arrives here (up streams)
            down_out = any(g["from"] == fi and g["dir"] == "down" for g in here)
            down_in = any(g["to"] == fi and g["dir"] == "down" for g in here)
            intake, dispatch = s["kind"] == "raw" and fi == 0, s["kind"] == "product" and fi == 0
            if intake:
                belts.append({"id": f"{s['id']}-INTAKE", "kind": "intake", "item": s["item"], "stream": s["id"], "rate": s["rate"], "tier": s["tier"],
                              "points": [[X, 0.5, zb_], [X, RACK_Y, zb_]]})
                openings.append({"wall": "S", "x": X, "z": zb_, "stream": s["id"], "kind": "intake"})
            if dispatch:
                belts.append({"id": f"{s['id']}-DISPATCH", "kind": "dispatch", "item": s["item"], "stream": s["id"], "rate": s["rate"], "tier": s["tier"],
                              "points": [[X, RACK_Y, zb_], [X, 0.5, zb_]]})
                openings.append({"wall": "S", "x": X, "z": zb_, "stream": s["id"], "kind": "dispatch"})
            if pts:   # the stream is tapped or joined on this floor: one header bus that flows one way
                bus_id = f"{f['id']}-BUS-{s['id']}"
                src = [y for y, k in pts if k == "join"]
                dst = [y for y, k in pts if k == "tap"]
                ends = []
                if up_in is not None:
                    src.append(up_in[1])
                    if up_in[0] == X:
                        ends.append(up_in[1])
                    else:   # offset arrival (above a branch floor): 1 m of belt west into a merger side input
                        pts.append((up_in[1], "join"))
                        belts.append({"id": f"{f['id']}-XIN-{s['id']}", "kind": "connector", "item": s["item"], "stream": s["id"], "rate": s["rate"], "tier": s["tier"],
                                      "points": [[up_in[0], up_in[1], zb_], [X + 1, up_in[1], zb_]]})
                if down_in or intake:
                    src.append(RACK_Y); ends.append(RACK_Y)
                if up_out is not None:
                    dst.append(up_out[1])
                    if up_out[0] == X:
                        ends.append(up_out[1])
                    else:   # branch: splitter side output, 1 m of belt east, then the riser to the next floor
                        pts.append((up_out[1], "tap"))
                        belts.append({"id": f"{f['id']}-XOUT-{s['id']}", "kind": "connector", "item": s["item"], "stream": s["id"], "rate": s["rate"], "tier": s["tier"],
                                      "points": [[X + 1, up_out[1], zb_], [up_out[0], up_out[1], zb_]]})
                if down_out or dispatch:
                    dst.append(RACK_Y); ends.append(RACK_Y)
                if not src:
                    issues.append(f"bus unfed: {f['id']} {s['id']} ({s['item']}) is tapped on this floor but nothing feeds its bus")
                if not dst:
                    issues.append(f"bus no outlet: {f['id']} {s['id']} ({s['item']}) is joined on this floor but goes nowhere")
                if src and dst and max(src) <= min(dst) + 1e-6:
                    north = True
                elif src and dst and min(src) >= max(dst) - 1e-6:
                    north = False
                else:
                    north = True
                    if src and dst:
                        issues.append(f"bus order: {f['id']} {s['id']} ({s['item']}) has sources (y {sorted(src)}) and destinations (y {sorted(dst)}) interleaved; one bus cannot feed them")
                ys = sorted({y for y, _ in pts} | set(ends))
                if len(ys) >= 2:
                    a, b = (ys[0], ys[-1]) if north else (ys[-1], ys[0])
                    belts.append({"id": bus_id, "kind": "bus", "item": s["item"], "stream": s["id"], "rate": s["rate"], "tier": s["tier"],
                                  "points": [[X, a, zb_], [X, b, zb_]], "dir": "N" if north else "S"})
                    for y, k in pts:
                        nodes.append({"kind": "splitter" if k == "tap" else "merger", "x": X, "y": y, "z": zb_, "lane": bus_id, "stream": s["id"]})
            for tr, cols_v in sorted(east.items()):
                east_net_in = trunk_dir[tr]
                ty, zt, zb = tr * S + TRUNK_Y0 + TRUNK_DY * f["trunk"][s["id"]]["slot"], f["zTrunk"], f["zBus"]
                tcols = sorted((tc, f["localCols"][f"{tc}:{tr}:{s['id']}"]) for tc, _ in cols_v)
                tid = f"{f['id']}-TRUNK{chr(65 + tr)}-{s['id']}"
                line = [[s["x"], ty, zb], [s["x"] + 1, ty, zb], [s["x"] + 1, ty, zt], [tcols[-1][1], ty, zt]]
                belts.append({"id": tid, "kind": "trunk", "item": s["item"], "stream": s["id"], "rate": s["rate"], "tier": s["tier"],
                              "points": line if east_net_in else line[::-1], "dir": "E" if east_net_in else "W", "tileRow": chr(65 + tr)})
                for tc, cx in tcols:
                    v = dict(cols_v)[tc]
                    col_in = sum(1 for _, k in v if k == "tap") >= sum(1 for _, k in v if k == "join")
                    yc = ty + TRUNK_TAP
                    ys = [y for y, _ in v]
                    far = max(ys)
                    path = [[cx, ty, zt], [cx, yc, zt], [cx, yc, zb], [cx, far, zb]]
                    lid = f"{f['id']}-LBUS{chr(65 + tr)}{tc + 1}-{s['id']}"
                    belts.append({"id": lid, "kind": "bus", "item": s["item"], "stream": s["id"], "rate": s["rate"], "tier": s["tier"],
                                  "points": path if col_in else path[::-1], "dir": "N" if col_in else "S", "tileColumn": tc + 1})
                    nodes.append({"kind": "splitter" if col_in else "merger", "x": cx, "y": ty, "z": zt, "lane": tid, "stream": s["id"]})
                    for y, k in v:
                        nodes.append({"kind": "splitter" if k == "tap" else "merger", "x": cx, "y": y, "z": zb, "lane": lid, "stream": s["id"]})
            rpos = lambda g: s["riserPos"].get(g["from"], [s["x"], RACK_Y]) if g["dir"] == "up" else [s["x"], RACK_Y]
            for g in s["segments"]:
                lo_f = min(g["from"], g["to"])
                if lo_f == fi:
                    up = floors[fi + 1]
                    rx, ry = rpos(g)
                    risers.append({"stream": s["id"], "item": s["item"], "x": rx, "y": ry, "z0": f["zBus"], "z1": f["height"] + up["zBus"],
                                   "dir": g["dir"], "rate": g["rate"], "tier": g["tier"], "to": up["id"]})
                elif lo_f == fi - 1:
                    ox, oy = rpos(g)
                    openings.append({"slab": True, "x": ox, "y": oy, "stream": s["id"], "kind": "lift-passthrough", "dir": g["dir"]})

        # walls: 8 m panels, 4 m tiers. The tower door sits at the stair landing for this floor.
        tiers = wall_tiers(f["height"])
        land_north = int(round(f["ffl"] / FLIGHT)) % 2 == 1
        door_y = STAIR_Y0 + (STAIR_D - 2 if land_north else 2)
        walls = []
        for side, n, fixed in (("S", int(L // BAY), 0.0), ("N", int(L // BAY), W), ("W", int(W // BAY), 0.0), ("E", int(W // BAY), L)):
            for b in range(n):
                a0, a1 = b * BAY, (b + 1) * BAY
                for t, (z0, z1) in enumerate(tiers):
                    kind = facade_kind(b, n, t, tiers, S)
                    if side == "W" and t == 0 and a0 <= door_y < a1:
                        kind = "door"
                    for o in openings:
                        if o.get("wall") == side and a0 <= o["x"] < a1 and z0 <= o["z"] < z1 + (2 if kind == "band" else 0):
                            kind = "opening"
                    walls.append({"side": side, "a0": a0, "a1": a1, "fixed": fixed, "z0": z0, "z1": z1, "kind": kind})
        f["door"] = {"x": 0.0, "y": door_y, "landing": "north" if land_north else "south"}
        # slab: full 8x8 m foundation tiles; lift passthroughs listed as openings
        slab = {"z": 0.0, "thickness": 1.0, "tiles": [[i * BAY + BAY / 2, j * BAY + BAY / 2] for i in range(int(L // BAY)) for j in range(int(W // BAY))]}
        columns = [{"x": i * BAY, "y": y} for i in range(int(L // BAY) + 1) for y in (0.0, W)] + \
                  [{"x": x, "y": j * BAY} for j in range(1, int(W // BAY)) for x in (0.0, L)]
        # zones
        zones.append({"kind": "core", "label": "ENTRANCE / CONTROL", "x0": 0, "x1": C, "y0": 0, "y1": W})
        zones.append({"kind": "header", "label": "DISTRIBUTION HEADER (overhead)", "x0": C, "x1": x0, "y0": 0, "y1": W})
        if f.get("localHeaderM"):
            for key in sorted({tuple(map(int, k.split(":")[:2])) for k in f["localCols"]}):
                tc, tr = key
                zones.append({"kind": "header", "label": f"LOCAL HEADER {chr(65 + tr)}{tc + 1}", "x0": tc * S, "x1": tc * S + f["localHeaderM"], "y0": tr * S, "y1": min(W, (tr + 1) * S)})
            for tr in sorted({tr for t in f["trunk"].values() for tr in t["rows"]}):
                zones.append({"kind": "trunk", "label": f"TRUNK {chr(65 + tr)} (+{f['zTrunk']:.0f} m, {len(f['trunk'])} std slots)", "x0": x0, "x1": L - END,
                              "y0": tr * S + TRUNK_Y0 - 1, "y1": tr * S + TRUNK_Y0 + TRUNK_DY * (len(f["trunk"]) - 1) + 1})
        if W - f["depth"] >= BAY:
            zones.append({"kind": "expansion", "label": "FUTURE EXPANSION", "x0": x0, "x1": L - END, "y0": f["depth"] - PERIM + aisle, "y1": W - PERIM})
        signs.append({"x": 0.5, "y": door_y + 3, "z": 3.0, "yaw": 90, "text": f"{f['id']} {f['name'].upper()}", "label": f"FFL +{f['ffl']:.0f} m"})
        f.update({"slab": slab, "walls": walls, "columns": columns, "machines": mach, "nodes": nodes, "belts": belts, "lifts": lifts,
                  "risers": risers, "openings": openings, "power": {"poles": poles, "lines": plines},
                  "signs": signs if spec.get("signs", True) else [], "zones": zones})   # signs: false without the Label Sign Bundle
        f["frame"] = frame_beams(f, L, W, S, pilasters=False)   # docs/17; the hall's perimeter columns stand at the joints
        f["lights"] = light_grid(f, L, W, S) if spec.get("lights", True) else []
        f["powerMW"] = round(sum(m["powerMW"] for m in mach), 1)
        f["walk"] = walk_check(f, L, W) if walk else {"machines": len(f["machines"]), "reachable": len(f["machines"]), "unreachable": [], "freeFloorReachedPct": None, "maxWalkM": None, "skipped": True}

    # stair tower: switchback, two 4 m lanes, flights of catwalk stairs (4 m rise over 4 m), 8x4 m landings at each end
    flights, landings = [], []
    for k in range(int(roof // FLIGHT)):
        zf = k * FLIGHT
        lane_a = k % 2 == 0
        x0l = STAIR_X0 if lane_a else STAIR_X0 + STAIR_W / 2
        y_from, y_to = (STAIR_Y0 + 4, STAIR_Y0 + 8) if lane_a else (STAIR_Y0 + 8, STAIR_Y0 + 4)
        owner = max(i for i, fl in enumerate(floors) if fl["ffl"] <= zf + 1e-6)
        flights.append({"x0": x0l, "x1": x0l + STAIR_W / 2, "yFrom": y_from, "yTo": y_to, "z0": zf, "z1": zf + FLIGHT, "floor": floors[owner]["id"]})
    for k in range(int(roof // FLIGHT) + 1):
        zl = k * FLIGHT
        north = k % 2 == 1
        y0l = STAIR_Y0 + 8 if north else STAIR_Y0
        landings.append({"x0": STAIR_X0, "x1": STAIR_X0 + STAIR_W, "y0": y0l, "y1": y0l + 4, "z": zl, "floorLanding": any(abs(fl["ffl"] - zl) < 1e-6 for fl in floors) or abs(zl - roof) < 1e-6})
    stair = {"x0": STAIR_X0, "x1": STAIR_X0 + STAIR_W, "y0": STAIR_Y0, "y1": STAIR_Y0 + STAIR_D, "flightRise": FLIGHT, "flights": flights, "landings": landings,
             "note": "catwalk stairs, 4 m rise per 4 m run; landings are catwalk decks with railings on open edges"}

    for fl in floors:
        for r in fl["rows"]:
            r.pop("cursor", None)
    tiles, couplings = make_tiles(floors, stair, L, W, S, designer, issues)
    stats = {
        "building": {"lengthM": L, "widthM": W, "heightM": roof, "floors": nF, "coreM": C, "headerM": H, "headerColumns": len(cols)},
        "floors": [{"id": f["id"], "name": f["name"], "ffl": f["ffl"], "height": f["height"], "rows": len(f["rows"]), "machines": len(f["machines"]),
                    "powerMW": f["powerMW"], "depthUsedM": f["depth"], "expansionM": W - f["depth"],
                    "utilisation": round(sum(m["w"] * m["l"] for m in f["machines"]) / (L * W), 3), "walk": f["walk"]} for f in floors],
        "streams": {"total": len(streams), "risers": sum(1 for s in streams if s["segments"]), "internal": sum(1 for s in streams if s["kind"] == "internal"),
                    "backflow": [s["id"] for s in streams if s["kind"] != "product" and any(g["dir"] == "down" for g in s["segments"])],
                    "liftSegments": sum(len(s["segments"]) for s in streams)},
        "elements": {k: sum(len(f[k]) for f in floors) for k in ("machines", "nodes", "belts", "lifts", "risers")},
        "walkable": all(f["walk"]["unreachable"] == [] for f in floors),
        "modules": module_catalogue(floors, steps),
        "tiles": {"designer": designer, "sizeM": S, "count": len(tiles), "distinct": len({t["design"] for t in tiles}), "perFloor": {f["id"]: sum(1 for t in tiles if t["floor"] == f["id"]) for f in floors},
                  "couplings": {"belt": sum(1 for c in couplings if c["kind"] == "belt"), "lift": sum(1 for c in couplings if c["kind"] == "lift")}},
        "headroomM": LANE_Z0 - 1.0,
    }
    cap = spec.get("maxBelt")   # technology level: highest unlocked belt/lift tier (techlevel.py)
    if cap:
        rank = lambda t: int(t[2:]) if t and t.startswith("Mk") and t[2:].isdigit() else 99
        over = sorted({(e.get("id") or e.get("stream") or e.get("item"), e["tier"]) for f in floors for k in ("belts", "lifts", "risers") for e in f[k] if rank(e.get("tier")) > rank(cap)})
        if over:
            issues.append(f"tier: {len(over)} belts/lifts need more than {cap} (highest unlocked): " + ", ".join(f"{a} {b}" for a, b in over[:6]))
    meta = {"project": spec.get("project", plan["target"]), "title": spec.get("name", ""), "rev": spec.get("rev", "A"), "units": "m",
            "target": plan["target"], "ratePerMin": plan["ratePerMin"], "spec": spec,
            "conventions": {"origin": "building SW corner at L1 floor level", "axes": "X east (length), Y north (width), Z up; element z is local to its floor",
                            "machineYaw": "0 = inputs on -Y (south), outputs on +Y (north)", "laneZ0": LANE_Z0, "lanePitch": [LANE_DY, LANE_DZ], "portZ": PORT_Z}}
    return {"meta": meta, "building": {"length": L, "width": W, "height": roof, "core": [0, C], "header": [C, x0], "rows": [x0, L - END], "rackY": RACK_Y, "archetype": archetype},
            "site": {"cells": int(spec.get("cells", 1)), "pitchM": L + 16.0, "arrangement": "identical cells side by side along X, 16 m road between them; each cell is this whole model",
                     "offsetsM": [[k * (L + 16.0), 0.0, 0.0] for k in range(int(spec.get("cells", 1)))]},
            "floors": floors, "stair": stair, "tiles": tiles, "couplings": couplings, "streams": streams, "flows": flows,
            "steps": [dict(s, floor=fid(floor_of[s["item"]])) for s in plan["steps"]], "raw": plan["raw"], "stats": stats, "issues": issues}


def module_catalogue(floors, steps):
    """Row modules with the same signature (machine, count, recipe inputs, lane layout) are identical up to translation:
    calibrate one in the game, then reuse it everywhere it appears."""
    sig = defaultdict(list)
    for f in floors:
        for ri, r in enumerate(f["rows"]):
            key = " + ".join(f"{sg['n']}x{steps[sg['item']]['machine']}[{len(steps[sg['item']]['inputs'])}in]" for sg in r["segs"])
            sig[key].append(f"{f['id']}-R{ri + 1}")
    lib = [{"module": k, "uses": len(v), "rows": v} for k, v in sorted(sig.items(), key=lambda kv: -len(kv[1]))]
    return {"distinct": len(lib), "rows": sum(len(v) for v in sig.values()), "library": lib}


def split_belt(b, S, gap=COUPLING_GAP):
    """Split an axis-aligned 3D polyline at tile cuts. Returns pieces and the cut points between them."""
    pieces, cur, cuts_at = [], [list(b["points"][0])], []
    for p, q in zip(b["points"], b["points"][1:]):
        for ax in (0, 1):
            if abs(q[ax] - p[ax]) > 1e-6 and abs(q[1 - ax] - p[1 - ax]) < 1e-6:
                d = 1 if q[ax] > p[ax] else -1
                lo, hi = sorted((p[ax], q[ax]))
                cs = [S * k for k in range(int(lo // S) + 1, int(hi // S) + 1) if lo + 1e-6 < S * k < hi - 1e-6]
                for c in (cs if d > 0 else cs[::-1]):
                    end = list(p); end[ax] = c - d * gap; cur.append(end); pieces.append(cur)
                    at = list(p); at[ax] = c; cuts_at.append(at)
                    start = list(p); start[ax] = c + d * gap; cur = [start]
                break
        cur.append(list(q))
    pieces.append(cur)
    out = []
    for k, pts in enumerate(pieces):
        dedup = [pts[0]] + [pt for a, pt in zip(pts, pts[1:]) if any(abs(u - v) > 1e-6 for u, v in zip(a, pt))]
        out.append(dict(b, id=f"{b['id']}" + (f"~{k + 1}" if len(pieces) > 1 else ""), points=dedup))
    return out, cuts_at


def design_key(t):
    """What a tile's blueprint holds, relative to the tile's south-west corner, without names, tags or items on belts.
    Tiles with the same key are the same blueprint: write it once, place it several times (also across plants)."""
    import hashlib
    x0, y0 = t["x0"], t["y0"]
    r = lambda v: round(v, 2)
    P = lambda x, y, *z: (r(x - x0), r(y - y0), *map(r, z))
    pos = {}
    for m in t.get("machines", []):
        pos[m.get("tag")] = P(m["x"], m["y"], m.get("z", 0))
    for p in t.get("poles", []):
        pos[p.get("id")] = P(p["x"], p["y"], p.get("z", 0))
    wall = lambda w: (w["side"], r(w["a0"] - (x0 if w["side"] in "SN" else y0)), r(w["a1"] - (x0 if w["side"] in "SN" else y0)),
                      r(w["fixed"] - (y0 if w["side"] in "SN" else x0)), w["z0"], w["z1"], w["kind"])
    pts = lambda b: tuple(P(*q[:2], *(q[2:3] or [0])) for q in b["points"])
    k = {
        "size": [r(v) for v in t["size"]], "z": [t.get("z0"), t.get("z1")],
        "slab": sorted(P(*c) for c in t.get("slab", [])),
        "walls": sorted(wall(w) for w in t.get("walls", [])),
        "columns": sorted(P(c["x"], c["y"]) for c in t.get("columns", [])),
        "frame": sorted((b["role"], P(*b["p0"]), P(*b["p1"])) for b in t.get("frame", [])),
        "lights": sorted(P(l["x"], l["y"], l["z"]) for l in t.get("lights", [])),
        "machines": sorted((m["class"], m.get("recipe"), r(m.get("clock", 1)), r(m.get("yaw", 0)), *P(m["x"], m["y"], m.get("z", 0))) for m in t.get("machines", [])),
        "nodes": sorted((n["kind"], *P(n["x"], n["y"], n.get("z", 0))) for n in t.get("nodes", [])),
        "lifts": sorted((l.get("tier"), l.get("dir"), *P(l["x"], l["y"], l["z0"], l["z1"])) for l in t.get("lifts", [])),
        "risers": sorted((l.get("tier"), l.get("dir"), l.get("part"), *P(l["x"], l["y"], l["z0"], l["z1"])) for l in t.get("risers", [])),
        "belts": sorted((b.get("tier"), pts(b)) for b in t.get("belts", [])),
        "pipes": sorted((b.get("tier"), pts(b)) for b in t.get("pipes", [])),
        "rails": sorted(pts(b) for b in t.get("rails", [])),
        "passthroughs": sorted(P(o["x"], o["y"]) for o in t.get("passthroughs", [])),
        "poles": sorted(P(p["x"], p["y"], p.get("z", 0)) for p in t.get("poles", [])),
        "powerLines": sorted(tuple(sorted((pos.get(a), pos.get(b)), key=str)) for a, b in t.get("powerLines", [])),
        "signs": sorted((sg.get("text"), sg.get("label"), *P(sg["x"], sg["y"], sg.get("z", 0))) for sg in t.get("signs", [])),
        "fluidNodes": sorted((n.get("kind"), *P(n["x"], n["y"], n.get("z", 0))) for n in t.get("fluidNodes", [])),
        "flights": sorted((*P(f["x0"], f["yFrom"]), r(f["x1"] - x0), r(f["yTo"] - y0), f["z0"], f["z1"]) for f in t.get("flights", [])),
        "landings": sorted((*P(l["x0"], l["y0"]), r(l["x1"] - x0), r(l["y1"] - y0), l["z"]) for l in t.get("landings", [])),
    }
    return hashlib.sha1(json.dumps(k, sort_keys=True, default=str).encode()).hexdigest()[:12]


def make_tiles(floors, stair, L, W, S, designer, issues, roof=True):
    """Cut the model into designer tiles. Also used by facility.py: stair may be None (no stair tower) and roof=False
    (open pad). Pipes and rails are cut like belts (pipe/rail couplings); hand-placed machines go to tile["handPlaced"]."""
    nx, ny = math.ceil(L / S - 1e-9), math.ceil(W / S - 1e-9)
    tiles, couplings = {}, []
    pole_tile, mach_tile = {}, {}

    def tile(f, x, y):
        i, j = min(nx - 1, max(0, int(x // S))), min(ny - 1, max(0, int(y // S)))
        tid = f"{f['id']}-{chr(65 + j)}{i + 1}"
        if tid not in tiles:
            tiles[tid] = {"id": tid, "floor": f["id"], "ffl": f["ffl"], "height": f["height"], "col": i + 1, "row": chr(65 + j),
                          "x0": i * S, "x1": min((i + 1) * S, L), "y0": j * S, "y1": min((j + 1) * S, W), "z0": -1.0, "z1": f["height"] - 1.0,
                          "slab": [], "walls": [], "columns": [], "machines": [], "nodes": [], "lifts": [], "belts": [], "risers": [],
                          "passthroughs": [], "poles": [], "powerLines": [], "signs": [], "pipes": [], "fluidNodes": [], "rails": [], "handPlaced": [],
                          "frame": [], "lights": []}
        return tiles[tid]

    for f in floors:
        for t in f["slab"]["tiles"]:
            tile(f, *t)["slab"].append(t)
        for w in f["walls"]:
            mid = (w["a0"] + w["a1"]) / 2
            x, y = (mid, w["fixed"]) if w["side"] in ("S", "N") else (w["fixed"], mid)
            tile(f, x - (0.1 if w["side"] == "E" else 0), y - (0.1 if w["side"] == "N" else 0))["walls"].append(w)
        for c in f["columns"]:
            tile(f, c["x"] - (0.1 if c["x"] >= L else 0), c["y"] - (0.1 if c["y"] >= W else 0))["columns"].append(c)
        for bm in f.get("frame", []):   # beams are cut at the tile joints (frame_beams, rack_beams): the midpoint picks the tile
            mx, my = (bm["p0"][0] + bm["p1"][0]) / 2, (bm["p0"][1] + bm["p1"][1]) / 2
            tile(f, mx - (0.1 if mx >= L else 0), my - (0.1 if my >= W else 0))["frame"].append(bm)
        for lt in f.get("lights", []):
            tile(f, lt["x"], lt["y"])["lights"].append(lt)
        for m in f["machines"]:
            tile(f, m["x"], m["y"])["handPlaced" if m.get("handPlaced") else "machines"].append(m)
        for n in f["nodes"]:
            tile(f, n["x"], n["y"])["nodes"].append(n)
        for lf in f["lifts"]:
            tile(f, lf["x"], lf["y"])["lifts"].append(lf)
        for p in f["power"]["poles"]:
            tile(f, p["x"], p["y"])["poles"].append(p)
        pole_tile.update({p["id"]: tile(f, p["x"], p["y"])["id"] for p in f["power"]["poles"]})
        mach_tile.update({m["tag"]: tile(f, m["x"], m["y"])["id"] for m in f["machines"]})
        for a, b in f["power"]["lines"]:   # floor-to-floor links (L1-PR -> L2-PR) become power couplings between the floor tiles
            ta, tb = pole_tile.get(a) or mach_tile.get(a), pole_tile.get(b) or mach_tile.get(b)
            if ta and ta == tb:
                tiles[ta]["powerLines"].append([a, b])
            elif ta and tb:
                couplings.append({"id": f"C-{len(couplings) + 1:03d}", "kind": "power", "floor": f["id"], "tiles": [ta, tb], "from": a, "to": b})
        for sg in f.get("signs", []):
            tile(f, sg["x"], sg["y"])["signs"].append(sg)
        for b in f["belts"]:
            pieces, cuts = split_belt(b, S)
            for pc in pieces:
                xs, ys = [p[0] for p in pc["points"]], [p[1] for p in pc["points"]]
                tile(f, (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)["belts"].append(pc)
            for at in cuts:
                couplings.append({"id": f"C-{len(couplings) + 1:03d}", "kind": "belt", "floor": f["id"], "belt": b["id"], "item": b["item"], "stream": b["stream"],
                                  "tier": b["tier"], "at": at, "gapM": 2 * COUPLING_GAP})
        for kind, key in (("pipe", "pipes"), ("rail", "rails")):
            for b in f.get(key, []):
                pieces, cuts = split_belt(b, S)
                for pc in pieces:
                    xs, ys = [p[0] for p in pc["points"]], [p[1] for p in pc["points"]]
                    tile(f, (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)[key].append(pc)
                for at in cuts:
                    couplings.append({"id": f"C-{len(couplings) + 1:03d}", "kind": kind, "floor": f["id"], kind: b["id"], "item": b.get("fluid") or b.get("item"),
                                      "tier": b.get("tier"), "at": at, "gapM": 2 * COUPLING_GAP})
        for fn in f.get("fluidNodes", []):
            tile(f, fn["x"], fn["y"])["fluidNodes"].append(fn)
        for o in f.get("openings", []):
            if o.get("slab"):
                tile(f, o["x"], o["y"])["passthroughs"].append(o)
    for fi, f in enumerate(floors):
        for rz in f.get("risers", []):
            up = floors[fi + 1]
            lower = dict(rz, z0=rz["z0"], z1=f["height"] - 1.0, part="lower")
            upper = dict(rz, z0=0.0, z1=up["zBus"], part="upper")
            if rz["dir"] == "down":
                lower["z0"], lower["z1"] = f["height"] - 1.0, rz["z0"]
                upper["z0"], upper["z1"] = up["zBus"], 0.0
            ta, tb = tile(f, rz["x"], rz["y"]), tile(up, rz["x"], rz["y"])
            ta["risers"].append(lower); tb["risers"].append(upper)
            lower["seg"], upper["seg"] = len(couplings), len(couplings)
            couplings.append({"id": f"C-{len(couplings) + 1:03d}", "kind": "lift", "floor": up["id"], "tiles": [ta["id"], tb["id"]], "item": rz["item"],
                              "stream": rz["stream"], "tier": rz["tier"], "at": [rz["x"], rz["y"], up["ffl"]], "via": "lift floor hole (passthrough) in the upper slab"})
    # pure pass-through floors: the arriving part and the leaving part meet at the bus level with no bus to feed,
    # so they become one continuous lift from floor hole to slab ("through" part)
    for t in tiles.values():
        rs = t.get("risers") or []
        merged, used = [], set()
        for i, a in enumerate(rs):
            for j, b in enumerate(rs):
                if i != j and i not in used and j not in used and a["part"] == "upper" and b["part"] == "lower" and a["stream"] == b["stream"] \
                        and abs(a["x"] - b["x"]) < 1e-6 and abs(a["y"] - b["y"]) < 1e-6:
                    z = sorted({a["z0"], a["z1"], b["z0"], b["z1"]})
                    lo_, hi_ = z[0], z[-1]
                    merged.append(dict(b, part="through", z0=lo_ if b["dir"] == "up" else hi_, z1=hi_ if b["dir"] == "up" else lo_))
                    used |= {i, j}
        if merged:
            t["risers"] = [r for k, r in enumerate(rs) if k not in used] + merged
    # stair tower tiles: one per floor (8 x 12 m), flights that start on that floor plus its floor landing
    for f in (floors if stair else []):
        st = {"id": f"{f['id']}-ST", "floor": f["id"], "ffl": f["ffl"], "height": f["height"], "col": 0, "row": "ST",
              "x0": stair["x0"], "x1": stair["x1"], "y0": stair["y0"], "y1": stair["y1"], "z0": 0.0, "z1": f["height"],
              "flights": [dict(fl, z0=fl["z0"] - f["ffl"], z1=fl["z1"] - f["ffl"]) for fl in stair["flights"] if fl["floor"] == f["id"]],
              "landings": [dict(ld, z=ld["z"] - f["ffl"]) for ld in stair["landings"] if f["ffl"] - 1e-6 <= ld["z"] < f["ffl"] + f["height"] - 1e-6]}
        tiles[st["id"]] = st
    top = floors[-1]
    if stair and roof:
        tiles["RF-ST"] = {"id": "RF-ST", "floor": "RF", "ffl": top["ffl"] + top["height"], "height": 1.0, "col": 0, "row": "ST", "x0": stair["x0"], "x1": stair["x1"],
                          "y0": stair["y0"], "y1": stair["y1"], "z0": 0.0, "z1": 1.0, "flights": [],
                          "landings": [dict(ld, z=0.0) for ld in stair["landings"] if abs(ld["z"] - (top["ffl"] + top["height"])) < 1e-6]}
    # roof slab tiles; roof = a list of roof heights per tile column gives a stepped roof (process blocks)
    for i in (range(nx) if roof else []):
        rz = roof[i] if isinstance(roof, (list, tuple)) else top["ffl"] + top["height"]
        for j in range(ny):
            tid = f"RF-{chr(65 + j)}{i + 1}"
            x0, x1, y0, y1 = i * S, min((i + 1) * S, L), j * S, min((j + 1) * S, W)
            tiles[tid] = {"id": tid, "floor": "RF", "ffl": rz, "height": 1.0, "col": i + 1, "row": chr(65 + j), "x0": x0, "x1": x1, "y0": y0, "y1": y1,
                          "z0": -1.0, "z1": 0.0, "slab": [[x + BAY / 2, y + BAY / 2] for x in range(int(x0), int(x1), int(BAY)) for y in range(int(y0), int(y1), int(BAY))]}
    # size check against the designer cube
    for t in tiles.values():
        dx, dy, dz = t["x1"] - t["x0"], t["y1"] - t["y0"], t["z1"] - t["z0"]
        t["size"] = [dx, dy, dz]
        if max(dx, dy, dz) > S + 1e-6:
            issues.append(f"tile {t['id']} is {dx:.0f}x{dy:.0f}x{dz:.0f} m, larger than the {designer} designer ({S:.0f} m)")
    order = sorted(tiles.values(), key=lambda t: (t["ffl"], t["row"] != "ST", t["row"], t["col"]))
    for k, t in enumerate(order):
        t["placeOrder"] = k + 1
        t["offset"] = [t["x0"], t["y0"], t["ffl"]]   # tile SW corner relative to the building origin (SW corner, L1 floor level)
        t["design"] = design_key(t)
    return order, couplings


def wall_tiers(height):
    """Wall rows of a shell: 4 m panels from the floor, then 1 m bands up to 1 m under the roof slab."""
    clear = height - 1.0
    tiers = [(t * 4.0, t * 4.0 + 4.0) for t in range(int(clear // 4))]
    return tiers + [(z, z + 1.0) for z in [tiers[-1][1] + k for k in range(int(clear - tiers[-1][1]))]]


def facade_kind(b, n, t, tiers, S):
    """Facade pattern (docs/17): a solid 4 m plinth, steel bands under the roof, solid corner bays, and windows in bays
    between solid piers. The piers sit on the designer tile joints (every S metres), so every tile has the same facade.
    Low walls (one or two 4 m rows above the plinth) get a window ribbon; tall walls get vertical window strips in every
    other bay under a solid header row."""
    z0, z1 = tiers[t]
    if z1 - z0 < 4:
        return "band"
    full = [k for k, (a, c) in enumerate(tiers) if c - a >= 4]
    lb = int(round(b * BAY % S / BAY))   # bay index inside its tile
    if t == full[0] or b == 0 or b == n - 1 or lb == 0:
        return "concrete"
    if len(full) <= 3:
        return "window"
    if t == full[-1]:
        return "concrete"
    return "window" if lb % 2 == 1 else "concrete"


def column_tops(f, L, S):
    """Highest point of anything in each designer tile column (x from i*S to (i+1)*S) of a one-floor block."""
    nx = math.ceil(L / S - 1e-9)
    top = [0.0] * nx
    def hit(x0, x1, z):
        for i in range(max(0, int(x0 // S)), min(nx - 1, int(max(x0, x1 - 1e-6) // S)) + 1):
            top[i] = max(top[i], z)
    for m in f["machines"]:
        if not m.get("handPlaced") or m.get("onSlab"):
            hit(m["x"] - m["w"] / 2, m["x"] + m["w"] / 2, m.get("z", 0.0) + m.get("h", 4.0))
    for k in ("belts", "pipes", "rails"):
        for e in f.get(k, []):
            for a, c in zip(e["points"], e["points"][1:]):
                hit(min(a[0], c[0]), max(a[0], c[0]), max(a[2], c[2]) + 1.0)
    for n in f.get("nodes", []) + f.get("fluidNodes", []):
        hit(n["x"] - 1, n["x"] + 1, n.get("z", 0.0) + 1.0)
    for lf in f.get("lifts", []):
        hit(lf["x"] - 1, lf["x"] + 1, max(lf["z0"], lf["z1"]) + 1.0)
    return top


def roof_steps(f, L, S, min_h=12.0, min_step=4.0):
    """Roof height per tile column: the block height over its tallest columns, lower over low columns (docks, small
    machines), but never under 12 m (three 4 m walls) and only where it drops at least 4 m."""
    H = f["height"]
    snap = lambda t: max(min_h, 4.0 * math.ceil((t + 1.5) / 4.0))   # whole 4 m wall rows, so neighbouring steps are 4 m or more
    return [H if H - snap(t) < min_step else snap(t) for t in column_tops(f, L, S)]


def blockers(f):
    """Boxes (x0, x1, y0, y1, z0, z1) of everything a wall, frame post or light must not cut: belts, pipes, rails, machines,
    lifts, nodes, poles and ports (f["ports"])."""
    boxes = []
    for k, (r, up) in (("belts", (0.5, 1.2)), ("pipes", (0.7, 0.7)), ("rails", (2.0, 1.0))):
        for e in f.get(k, []):
            for a, c in zip(e["points"], e["points"][1:]):
                boxes.append((min(a[0], c[0]) - r, max(a[0], c[0]) + r, min(a[1], c[1]) - r, max(a[1], c[1]) + r, min(a[2], c[2]) - 0.5, max(a[2], c[2]) + up))
    for m in f["machines"]:
        boxes.append((m["x"] - m["w"] / 2, m["x"] + m["w"] / 2, m["y"] - m["l"] / 2, m["y"] + m["l"] / 2, m.get("z", 0.0), m.get("z", 0.0) + m.get("h", 4.0)))
    for lf in f.get("lifts", []) + f.get("risers", []):
        boxes.append((lf["x"] - 1, lf["x"] + 1, lf["y"] - 1, lf["y"] + 1, min(lf["z0"], lf["z1"]), max(lf["z0"], lf["z1"]) + 1))
    for n in f.get("fluidNodes", []) + f.get("nodes", []):
        boxes.append((n["x"] - 1, n["x"] + 1, n["y"] - 1, n["y"] + 1, n.get("z", 0.0) - 1, n.get("z", 0.0) + 2))
    for p in f["power"]["poles"]:
        boxes.append((p["x"] - 0.5, p["x"] + 0.5, p["y"] - 0.5, p["y"] + 0.5, 0.0, 8.0))
    for p in f.get("ports", []):
        if p.get("mode") != "power":
            boxes.append((p["x"] - 1, p["x"] + 1, p["y"] - 1, p["y"] + 1, p.get("z", 0.0) - 1, p.get("z", 0.0) + 2))
    return boxes


def _hits(boxes, b):
    return any(x0 < b[1] and x1 > b[0] and y0 < b[3] and y1 > b[2] and z0 < b[5] and z1 > b[4] for x0, x1, y0, y1, z0, z1 in boxes)


def _split(p0, p1, S, cap=32.0):
    """An axis-aligned beam cut at the tile joints (every S m in x and y) and into pieces of at most cap metres."""
    ax = next(k for k in range(3) if abs(p1[k] - p0[k]) > 1e-6)
    a, b = sorted((p0[ax], p1[ax]))
    cuts = sorted({a, b} | ({k * S for k in range(int(a // S) + 1, int(b // S) + 1) if a < k * S < b} if ax < 2 else set()))
    out = []
    for c0, c1 in zip(cuts, cuts[1:]):
        n = max(1, math.ceil((c1 - c0) / cap - 1e-9))
        for k in range(n):
            q0, q1 = list(p0), list(p0)
            q0[ax], q1[ax] = c0 + (c1 - c0) * k / n, c0 + (c1 - c0) * (k + 1) / n
            out.append((q0, q1))
    return out


def frame_beams(f, L, W, S, heights=None, pilasters=True):
    """Facade frame (docs/17): structural beams on the wall plane, so the pivots stay on the slab edge like the walls.
    Pilasters (vertical) at the corners and every tile joint, up to the wall top; a plinth beam at +4 m and a cornice beam
    at the wall top along every run of bays without an opening. Each beam: {"role", "p0", "p1"} in floor coordinates."""
    nxc = math.ceil(L / S - 1e-9)
    heights = list(heights) if heights else [f["height"]] * nxc
    walls = [w for w in f["walls"] if not w.get("step")]
    opened = lambda side, a0, a1, z: any(w["side"] == side and w["kind"] == "opening" and w["a0"] < a1 - 1e-6 and w["a1"] > a0 + 1e-6 and w["z0"] - 0.5 < z < w["z1"] + 0.5 for w in walls)
    out = []
    for side, n_len, fixed in (("S", L, 0.0), ("N", L, W), ("W", W, 0.0), ("E", W, L)):
        ns = side in ("S", "N")
        P = (lambda a, z: [a, fixed, z]) if ns else (lambda a, z: [fixed, a, z])
        top = (lambda a: heights[min(nxc - 1, int(min(a, n_len - 1e-6) // S))] - 1.0) if ns else (lambda a: heights[0 if side == "W" else nxc - 1] - 1.0)
        joints = [k * S for k in range(int(n_len // S) + 1)] + ([n_len] if n_len % S else [])
        for a in joints:
            if not ns and a in (0.0, n_len):
                continue   # corners come with the S and N sides
            h = max(top(a - 1e-3) if a > 0 else top(a), top(a + 1e-3) if a < n_len else top(a))
            if pilasters and not opened(side, a - 4, a + 4, 2.0):
                out += [{"role": "pilaster", "p0": q0, "p1": q1} for q0, q1 in _split(P(a, 0.0), P(a, h), S)]
        for role, zf in (("plinth", lambda a: 4.0), ("cornice", top)):
            run = None
            for b in range(int(n_len // BAY)):
                a0, a1 = b * BAY, (b + 1) * BAY
                z = zf(a0)
                ok = not opened(side, a0, a1, z) and z > 4.5 - (role == "plinth")
                if ok and run and abs(run[2] - z) < 1e-6:
                    run[1] = a1
                else:
                    if run:
                        out += [{"role": role, "p0": q0, "p1": q1} for q0, q1 in _split(P(run[0], run[2]), P(run[1], run[2]), S)]
                    run = [a0, a1, z] if ok else None
            if run:
                out += [{"role": role, "p0": q0, "p1": q1} for q0, q1 in _split(P(run[0], run[2]), P(run[1], run[2]), S)]
    return out


def rack_beams(f, W, S, pitch=16.0):
    """Racks under the overhead tracks of a process block (docs/17): portal frames every 16 m (two posts, a beam under the
    lowest run and one over the highest) wherever belts or pipes run along the block above 3 m. Posts that would cut
    something are left out, and so is their portal."""
    runs = [(min(a[0], c[0]), max(a[0], c[0]), a[1], a[2]) for k in ("belts", "pipes") for e in f.get(k, []) for a, c in zip(e["points"], e["points"][1:])
            if abs(a[1] - c[1]) < 1e-6 and abs(a[2] - c[2]) < 1e-6 and abs(a[0] - c[0]) > 4 and a[2] >= 3.0]
    groups = []
    for r in sorted(runs, key=lambda r: r[2]):
        if groups and r[2] - groups[-1][-1][2] <= 4.0:
            groups[-1].append(r)
        else:
            groups.append([r])
    boxes, out = blockers(f), []
    for g in groups:
        y0, y1 = min(r[2] for r in g) - 1.25, max(r[2] for r in g) + 1.25
        zlo, zhi = min(r[3] for r in g) - 0.75, max(r[3] for r in g) + 1.5
        xa, xb = min(r[0] for r in g), max(r[1] for r in g)
        for x in [k * pitch for k in range(math.ceil(xa / pitch), int(xb // pitch) + 1)]:
            if not any(r[0] - 1 <= x <= r[1] + 1 for r in g):
                continue
            posts = [(x - 0.4, x + 0.4, y - 0.4, y + 0.4, 0.0, zhi) for y in (y0, y1)]
            if any(_hits(boxes, b) for b in posts) or y0 < 0.5 or y1 > W - 0.5:
                continue
            for y in (y0, y1):
                out += [{"role": "rack", "p0": q0, "p1": q1} for q0, q1 in _split([x, y, 0.0], [x, y, zhi], S)]
            for z in (zlo, zhi):
                out += [{"role": "rack", "p0": q0, "p1": q1} for q0, q1 in _split([x, y0, z], [x, y1, z], S)]
    return out


def light_grid(f, L, W, S, heights=None, per_tile=2):
    """Ceiling lights under the roof (docs/17): per_tile lights in each designer tile (along x, centred in y), hung from the
    underside of the roof slab, left out where something is in the way. Wired by hand (one chain per tile)."""
    nxc, nyc = math.ceil(L / S - 1e-9), math.ceil(W / S - 1e-9)
    heights = list(heights) if heights else [f["height"]] * nxc
    boxes, out = blockers(f), []
    for i in range(nxc):
        x0, x1 = i * S, min((i + 1) * S, L)
        for j in range(nyc):
            y = (j * S + min((j + 1) * S, W)) / 2
            for k in range(per_tile):
                x = x0 + (x1 - x0) * (k + 0.5) / per_tile
                z = heights[i] - 1.0   # pivot at the ceiling mount: the underside of the roof slab
                if not _hits(boxes, (x - 0.6, x + 0.6, y - 0.6, y + 0.6, z - 1.5, z)):
                    out.append({"x": round(x, 3), "y": round(y, 3), "z": z})
    return out


def shell_walls(f, L, W, S, doors=(), clear=1.0, heights=None):
    """Shell of a one-floor block (process blocks): the hall facade on all four slab edges, with a panel left open
    wherever a belt, pipe, lift, machine, pole or port meets the wall plane (within clear metres). doors: (side, a) pairs,
    a = position along the side; the plinth panel there is a door (a gate wall, or an open doorway). heights: roof height
    per tile column (roof_steps); each bay's wall reaches its column's roof, and a step wall closes each roof step."""
    nxc = math.ceil(L / S - 1e-9)
    heights = list(heights) if heights else [f["height"]] * nxc
    col_tiers = [wall_tiers(h) for h in heights]
    boxes = blockers(f)
    walls = []    # step walls on the joint between two tile columns of different roof height: from the lower roof up to the higher one
    steps = []
    for i in range(1, nxc):
        lo, hi = sorted((heights[i - 1], heights[i]))
        if hi > lo:
            up = [(lo + z0, lo + z1) for z0, z1 in wall_tiers(hi - lo)] if hi - lo >= 5 else [(lo + k, lo + k + 1.0) for k in range(int(hi - lo - 1))]
            steps.append(("E" if heights[i - 1] > heights[i] else "W", i * S, up))
    for side, n, fixed, tiers_of in [(sd, n, fx, None) for sd, n, fx in (("S", int(L // BAY), 0.0), ("N", int(L // BAY), W), ("W", int(W // BAY), 0.0), ("E", int(W // BAY), L))] + \
                                    [(sd, int(W // BAY), fx, up) for sd, fx, up in steps]:
        ns = side in ("S", "N")
        for b in range(n):
            a0, a1 = b * BAY, (b + 1) * BAY
            tiers = tiers_of or (col_tiers[min(nxc - 1, int(a0 // S))] if ns else col_tiers[0 if side == "W" else nxc - 1])
            for t, (z0, z1) in enumerate(tiers):
                kind = facade_kind(b, n, t, tiers, S)
                if t == 0 and not tiers_of and any(sd == side and a0 <= a < a1 for sd, a in doors):
                    kind = "door"
                for (x0, x1, y0, y1, bz0, bz1) in boxes:
                    p0, p1, q0, q1 = (y0, y1, x0, x1) if ns else (x0, x1, y0, y1)   # p: across the wall plane, q: along it
                    if p0 <= fixed + clear and p1 >= fixed - clear and q0 < a1 and q1 > a0 and bz0 < z1 and bz1 > z0:
                        kind = "opening"
                        break
                walls.append({"side": side, "a0": a0, "a1": a1, "fixed": fixed, "z0": z0, "z1": z1, "kind": kind, **({"step": True} if tiers_of else {})})
    return walls


def walk_check(f, L, W, ground=False):
    """Grid walk test at floor level. Obstacles are inflated by the player radius. Start at the stair-tower door.
    ground=True (process blocks): belts, pipes and fluid nodes lower than 2.5 m are obstacles too (halls keep every belt
    overhead, so it changes nothing there)."""
    nx, ny = int(L / CELL), int(W / CELL)
    blocked = bytearray(nx * ny)

    def rect(x0, y0, x1, y1):
        i0, i1 = max(0, int((x0 - PLAYER_R) / CELL)), min(nx - 1, int((x1 + PLAYER_R) / CELL))
        j0, j1 = max(0, int((y0 - PLAYER_R) / CELL)), min(ny - 1, int((y1 + PLAYER_R) / CELL))
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                blocked[i * ny + j] = 1

    for m in f["machines"]:
        rect(m["x"] - m["w"] / 2, m["y"] - m["l"] / 2, m["x"] + m["w"] / 2, m["y"] + m["l"] / 2)
    for lf in f["lifts"]:
        rect(lf["x"] - LIFT / 2, lf["y"] - LIFT / 2, lf["x"] + LIFT / 2, lf["y"] + LIFT / 2)
    for rz in f["risers"]:
        rect(rz["x"] - LIFT / 2, rz["y"] - LIFT / 2, rz["x"] + LIFT / 2, rz["y"] + LIFT / 2)
    for o in f["openings"]:  # risers arriving from below stand on this floor too
        if o.get("slab"):
            rect(o["x"] - LIFT / 2, o["y"] - LIFT / 2, o["x"] + LIFT / 2, o["y"] + LIFT / 2)
    for p in f["power"]["poles"]:
        rect(p["x"] - POLE / 2, p["y"] - POLE / 2, p["x"] + POLE / 2, p["y"] + POLE / 2)
    if ground:
        for k, half in (("belts", 0.5), ("pipes", 0.65)):
            for b in f.get(k, []):
                for a, c in zip(b["points"], b["points"][1:]):
                    if min(a[2], c[2]) < GROUND_CLEAR:
                        rect(min(a[0], c[0]) - half, min(a[1], c[1]) - half, max(a[0], c[0]) + half, max(a[1], c[1]) + half)
        for n in f.get("fluidNodes", []):
            if n["z"] < GROUND_CLEAR:
                rect(n["x"] - 1.0, n["y"] - 1.0, n["x"] + 1.0, n["y"] + 1.0)
    start = (int(0.5 / CELL) + 1, int(f["door"]["y"] / CELL)) if "door" in f else None
    if ground and start and f["door"].get("x", 0.0) > 0.5:   # a block's entrance sits at its dock end
        start = (min(nx - 2, int(f["door"]["x"] / CELL)), min(ny - 2, max(1, int(f["door"]["y"] / CELL))))
    if start is None:
        return {}
    si, sj = start
    dist = {}
    if not blocked[si * ny + sj]:
        dq = deque([(si, sj)]); dist[(si, sj)] = 0
        while dq:
            i, j = dq.popleft()
            for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                a, b = i + di, j + dj
                if 0 < a < nx - 1 and 0 < b < ny - 1 and not blocked[a * ny + b] and (a, b) not in dist:
                    dist[(a, b)] = dist[(i, j)] + 1; dq.append((a, b))
    free = nx * ny - sum(blocked)
    unreachable, far = [], 0.0
    for m in f["machines"]:
        best = None
        x0, y0, x1, y1 = m["x"] - m["w"] / 2 - REACH, m["y"] - m["l"] / 2 - REACH, m["x"] + m["w"] / 2 + REACH, m["y"] + m["l"] / 2 + REACH
        for i in range(max(0, int(x0 / CELL)), min(nx, int(x1 / CELL) + 1)):
            for j in range(max(0, int(y0 / CELL)), min(ny, int(y1 / CELL) + 1)):
                d = dist.get((i, j))
                if d is not None and (best is None or d < best):
                    best = d
        if best is None:
            unreachable.append(m["tag"])
        else:
            far = max(far, best * CELL)
    return {"machines": len(f["machines"]), "reachable": len(f["machines"]) - len(unreachable), "unreachable": unreachable,
            "freeFloorReachedPct": round(100 * len(dist) / max(1, free), 1), "maxWalkM": round(far, 1), "start": "stair door (west wall)"}


if __name__ == "__main__":
    plan = json.load(open(sys.argv[1]))
    if block_route_reason(plan):   # fluids or machines without port data: not a hall (block.py, WP4)
        print(json.dumps({"error": block_route_reason(plan)})); sys.exit(1)
    spec = json.load(open(sys.argv[2]))
    designer = sys.argv[sys.argv.index("--designer") + 1] if "--designer" in sys.argv else spec.get("designer", "mk3")
    lay = build(plan, spec, designer)
    json.dump(lay, open(sys.argv[3], "w"), indent=1)
    print(json.dumps({"stats": lay["stats"], "issues": lay["issues"]}))
