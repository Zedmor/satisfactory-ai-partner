"""Facility models for base-planning sites (docs/12): coal power plant, central storage hub, raw-material outpost.
Master plan v2 (no hub, direct links, grid power): outposts dock towards whatever site their link goes to; power-line
links (mode 'power') are not part of any facility.
Usage: python3 -I facility.py <sf-game-data.json> <masterplan.json> <outdir> [--site ID] [--buffer-min 60]
Writes <outdir>/<SITE>/layout.json (the layout.json schema plus the facility extensions) and <outdir>/<SITE>/gates.json
(G2 facility checks). Production sites are not handled here: run the plant pipeline on masterplan plans/<F-ID>.json.

Conventions (same as layout.py): local metres, origin at the slab's SW corner, x east, y north, z up; overhead lanes at z 4+
with drops/rises at the machine ports (a belt port's lift stands 1.5 m outside the face); pipes end at the face point.
Building footprints and ports come from buildings.json (estimated until calibrated by the blueprint writer).
Unlock basis: the master plan's meta.unlocks (the tier, or the save's purchases from <run>/unlocks.json). Inside a site every
belt, lift, pipe and pump is the cheapest unlocked tier that carries its flow (headroom 1: blocks are copied, not enlarged);
pumps are planned by fluid.pump_chain (the fewest of one tier, each within the head before it, the first at the foot of the
climb when it can be). Outpost miners take the tier and clock the master plan chose per node.
"""
import json, math, os, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import layout as LY  # noqa: E402
import fluid as FL  # noqa: E402
import techlevel  # noqa: E402
from techlevel import tier_for  # noqa: E402

B = json.load(open(os.path.join(HERE, "buildings.json")))
DES = {"Mk1": 32.0, "Mk2": 40.0, "Mk3": 48.0}
RANK = {None: 0, "Mk1": 1, "Mk2": 2, "Mk3": 3}
LANE_Z, PORT_Z, LIFT_OUT = 4.0, 1.0, 1.5
SOURCE_HEAD_M = 10.0   # head an extractor gives (fluid.EXTRACTOR_HEAD)
EXTRACTOR_HEAD = FL.EXTRACTOR_HEAD   # m of head at every source (fluid.py)


def opt(argv, k, d):
    return argv[argv.index(k) + 1] if k in argv else d


def ceil8(v):
    return math.ceil(v / 8.0 - 1e-9) * 8.0


def rot(dx, dy, yaw):
    c, s = round(math.cos(math.radians(yaw))), round(math.sin(math.radians(yaw)))
    return dx * c - dy * s, dx * s + dy * c


def mk(tag, cls, x, y, yaw=0, **kw):
    b = B[cls]
    m = {"tag": tag, "class": cls, "machine": b["name"], "role": b["role"], "x": round(x, 3), "y": round(y, 3), "z": 0.0, "yaw": yaw,
         "w": b["w"], "l": b["l"], "h": b["h"], "calibrated": b.get("calibrated", False), **kw}

    def ports(kind, io, lift):
        """x, y: where the lift (belts) or the last pipe bend stands, 1.5 m beyond the bounding-box face along the port's
        outward normal; face: the connector point itself (may be recessed inside the box); z: connector height."""
        out = []
        nrm = (b.get("normals", {}).get(kind) or {}).get(io)
        names = ((b.get("conn") or {}).get(kind) or {}).get(io) or []
        for k, (dx, dy, dz) in enumerate(b[kind][io]):
            if nrm and k < len(nrm):
                nx, ny = nrm[k]
            else:
                on_y = abs(dy) * b["w"] >= abs(dx) * b["l"]
                nx, ny = (0, -1 if dy < 0 else 1) if on_y else ((-1 if dx < 0 else 1), 0)
            half = b["l"] / 2 if nx == 0 else b["w"] / 2
            along = dy * ny if nx == 0 else dx * nx
            d_out = max(LIFT_OUT, max(0.0, half - along) + 0.5)
            ox, oy = dx + nx * d_out, dy + ny * d_out
            rx, ry = rot(ox, oy, yaw); fx, fy = rot(dx, dy, yaw); nnx, nny = rot(nx, ny, yaw)
            out.append({"x": round(x + rx, 3), "y": round(y + ry, 3), "z": dz, "face": [round(x + fx, 3), round(y + fy, 3)], "normal": [nnx, nny],
                        "conn": names[k] if k < len(names) else None})
        return out
    m["in"], m["out"] = ports("belt", "in", True), ports("belt", "out", True)
    m["pipeIn"], m["pipeOut"] = ports("pipe", "in", False), ports("pipe", "out", False)
    return m


def clear_of_edges(lo, width, S, margin=1.0):
    """Shift the span [lo, lo + width] east until it (with margin) does not straddle a tile edge (a multiple of S), so a
    building or a belt end never sits on a tile cut. Spans wider than a tile are left where they are."""
    if width + 2 * margin > S:
        return lo
    edge = (math.floor((lo - margin) / S + 1e-9) + 1) * S
    return edge + margin if lo + width + margin > edge + 1e-6 else lo


def new_floor(name, L, W, height, door_y):
    return {"id": "L1", "index": 0, "name": name, "steps": [], "rowOrder": [], "rows": [], "depth": W, "zBus": LANE_Z, "zTrunk": None, "height": height,
            "trunk": {}, "localCols": {}, "localHeaderM": 0.0, "ffl": 0.0, "door": {"x": 0.0, "y": door_y, "landing": "west"},
            "slab": {"z": 0.0, "thickness": 1.0, "tiles": [[x + 4.0, y + 4.0] for x in range(0, int(L), 8) for y in range(0, int(W), 8)]},
            "walls": [], "columns": [], "machines": [], "nodes": [], "belts": [], "lifts": [], "risers": [], "openings": [],
            "power": {"poles": [], "lines": []}, "signs": [], "zones": [], "powerMW": 0.0, "walk": None, "pipes": [], "fluidNodes": [], "rails": []}


class Ctx:
    def __init__(self, gd, tl, basis=None):
        self.gd, self.tl = gd, tl
        self.basis = basis or {"basis": tl.get("basis", "tier")}   # meta.unlocks of the master plan, written into every layout
        self.tiers = [(b["tier"], b["rate"], b["class"]) for b in tl["belts"]]
        self.belt_upgrades = {}
        self.issues = []

    def upgrade_belts(self, choices):
        """Allow faster belts when their construction materials are more plentiful."""
        rates = {t: r for t, r, _ in self.tiers}
        if not isinstance(choices, dict) or any(
            src not in rates or not isinstance(dst, str) or dst not in rates or rates[dst] <= rates[src]
            for src, dst in choices.items()
        ):
            raise ValueError("beltUpgrades must map an unlocked belt tier to a faster unlocked tier")
        self.belt_upgrades = dict(choices)

    def tier(self, rate):
        for t, r, _ in self.tiers:
            if rate <= r + 1e-6:
                return self.belt_upgrades.get(t, t)
        self.issues.append(f"tier: {rate:g}/min needs more than {self.tiers[-1][0]} (highest unlocked)")
        return self.tiers[-1][0]

    def max_rate(self):
        return self.tiers[-1][1]

    def pipe(self, q):
        """Cheapest unlocked pipe that carries q m3/min."""
        p = tier_for(self.tl["pipes"], q)
        if p and q > p["rate"] + 1e-6:
            self.issues.append(f"tier: {q:g} m3/min needs more than pipe {p['tier']} (highest unlocked)")
        return p


def belt(f, bid, kind, item, rate, pts, ctx, **kw):
    b = {"id": bid, "kind": kind, "item": item, "stream": kw.pop("stream", bid), "rate": round(rate, 3), "tier": ctx.tier(rate),
         "points": [[round(v, 3) for v in p] for p in pts], **kw}
    f["belts"].append(b)
    return b


def poles_chain(f, pts, prefix, attach):
    """Mk1 poles (4 connections): pole k connects to its neighbours and to at most 2 machines."""
    ids = []
    for k, (x, y) in enumerate(pts):
        pid = f"{prefix}{k + 1:02d}"
        f["power"]["poles"].append({"id": pid, "x": round(x, 3), "y": round(y, 3), "z": 0.0})
        ids.append(pid)
        if k:
            f["power"]["lines"].append([ids[k - 1], pid])
        for tag in attach[k][:2]:
            f["power"]["lines"].append([pid, tag])
    return ids


def finish(site, kind, title, L, W, H, f, facility, ctx, designer, roof=False, ground=False):
    issues = ctx.issues
    S = DES.get(designer or "Mk1", 32.0)
    # tiles only hold what goes into the blueprint: on-slab hand placements (a 36 m generator under a Mk1 designer)
    # stand on the slab but do not set the tile height
    hp_poles = {p_["id"] for p_ in f["power"]["poles"] if p_.get("handPlaced")}
    off = {m["tag"] for m in f["machines"] if m.get("handPlaced") and not m.get("onSlab")}
    hand_all = {m["tag"] for m in f["machines"] if m.get("handPlaced")}      # wiring to any hand-placed building is done by hand
    tf = dict(f, machines=[m for m in f["machines"] if m["tag"] not in off],
              belts=[b_ for b_ in f["belts"] if not b_.get("handRouted")], pipes=[p_ for p_ in f["pipes"] if not p_.get("handRouted")],
              nodes=[n for n in f["nodes"] if not n.get("handPlaced")], fluidNodes=[n for n in f["fluidNodes"] if not n.get("handPlaced")],
              power=dict(f["power"], poles=[p_ for p_ in f["power"]["poles"] if p_["id"] not in hp_poles],
                         lines=[l_ for l_ in f["power"]["lines"] if not (set(l_) & (hp_poles | hand_all))]))
    facility["handRouted"] = {"belts": [b_["id"] for b_ in f["belts"] if b_.get("handRouted")], "pipes": [p_["id"] for p_ in f["pipes"] if p_.get("handRouted")],
                              "fluidNodes": [n.get("id") for n in f["fluidNodes"] if n.get("handPlaced")], "poles": sorted(hp_poles),
                              "powerLines": [l_ for l_ in f["power"]["lines"] if set(l_) & (hp_poles | hand_all)]}
    if any(m.get("onSlab") for m in f["machines"]):
        top = max([m["z"] + m["h"] for m in f["machines"] if not m.get("handPlaced")] +
                  [p_[2] + 1.0 for k in ("belts", "pipes") for b_ in f[k] for p_ in b_["points"]] +
                  [n["z"] + 1.0 for n in f["nodes"] + f.get("fluidNodes", [])] + [12.0])
        tf = dict(tf, height=min(f["height"], math.ceil(top + 1.0)))
    tiles, couplings = LY.make_tiles([tf], None, L, W, S, designer or "Mk1", issues, roof=roof)
    walkf = dict(f, machines=[m for m in f["machines"] if not m.get("handPlaced") or m.get("onSlab")])
    f["walk"] = LY.walk_check(walkf, L, W, ground=ground)   # ground: blocks have belts and pipes on the ground
    stats = {"building": {"lengthM": L, "widthM": W, "heightM": H, "floors": 1},
             "floors": [{"id": "L1", "name": f["name"], "ffl": 0.0, "height": f["height"], "machines": len(f["machines"]), "powerMW": f["powerMW"], "walk": f["walk"]}],
             "elements": {k: len(f[k]) for k in ("machines", "nodes", "belts", "lifts", "pipes", "fluidNodes", "rails")},
             "walkable": not f["walk"].get("unreachable"),
             "tiles": {"designer": designer, "sizeM": S, "count": len(tiles),
                       "couplings": {k: sum(1 for c in couplings if c["kind"] == k) for k in ("belt", "pipe", "rail", "power")}}}
    # world position of the local origin (slab SW corner); game y runs south, so the SW corner has the largest world y.
    # Outposts set it from their nodes; other sites are centred on the master-plan site point.
    facility.setdefault("origin", {"worldX": round(site["x"] - L / 2, 2), "worldY": round(site["y"] + W / 2, 2),
                                   "note": "site point = slab centre; local x = world x - worldX, local y = worldY - world y"})
    return {"meta": {"project": site["id"], "title": title, "rev": "A", "units": "m", "target": None, "ratePerMin": None,
                     "facility": {"kind": kind, "id": site["id"], "site": site["id"], "biome": site.get("biome"),
                                  "tier": ctx.tl["tier"], "mam": ctx.tl["mam"], "unlocks": ctx.basis, "designer": designer,
                                  "origin": {k: facility["origin"][k] for k in ("worldX", "worldY")},
                                  "world": {"x": site["x"], "y": site["y"], "z": site["z"], "yaw": 0}},
                     "conventions": {"origin": "slab SW corner", "axes": "X east, Y north, Z up", "machineYaw": "0 = as in buildings.json (inputs on -Y)",
                                     "laneZ0": LANE_Z, "portZ": PORT_Z, "beltPortLift": f"{LIFT_OUT} m outside the face", "pipePort": "face point"}},
            "building": {"length": L, "width": W, "height": H, "core": [0, 0], "header": [0, 0], "rows": [0, L], "rackY": 0.0, "archetype": kind},
            "site": {"cells": 1, "pitchM": L, "arrangement": "single facility", "offsetsM": [[0.0, 0.0, 0.0]]},
            "floors": [f], "stair": None, "tiles": tiles, "couplings": couplings, "streams": [], "flows": [], "steps": [], "raw": [],
            "facility": facility, "stats": stats, "issues": issues}


# ---------------------------------------------------------------- power plant
def fuel_power_plant(site, links, ctx, designer):
    """Fuel generators in one row on pipe headers (no water): the fuel comes in by pipe from the plant that refines it
    (the master plan's link). The top unlocked pipe sets how many generators one header feeds."""
    gd, tl = ctx.gd, ctx.tl
    gen = site["generator"]; n = site["count"]; b = B[gen]; fuel = site["fuel"]
    fe = next(x for x in gd["buildings"][gen]["fuels"] if name_of(gd, x["fuel"]["itemClassName"]) == fuel)
    each = fe["fuel"]["perMinute"]
    S = DES.get(designer or "Mk1", 32.0)
    x0, xsg, cur = 8.0, [], 8.0
    for k in range(n):
        lo = clear_of_edges(cur + 2.0, b["w"], S, 2.0)
        xsg.append(lo + b["w"] / 2); cur = lo + b["w"] + 2.0
    L = ceil8(cur + 6.0); yc = 10.0 + b["l"] / 2; W = ceil8(10.0 + b["l"] + 6.0); H = b["h"] + 2.0
    f = new_floor("Generator hall", L, W, H, 3.0)
    gmin = B.get(gen, {}).get("designer", {}).get("min")
    hand = RANK.get(gmin, 0) > RANK[designer or "Mk1"]
    prod = gd["buildings"][gen]["powerProduction"]
    gens = []
    for k in range(n):
        m = mk(f"FG-{101 + k}", gen, xsg[k], yc, 0, fuel=fuel, clock=1.0, powerMW=-prod, item=None,
               **({"handPlaced": True, "onSlab": True, "reason": f"needs the {gmin} designer (have {designer or 'none'}): place on the slab by hand"} if hand else {}))
        f["machines"].append(m); gens.append(m)
    in_l = [l for l in links if l["to"] == site["id"] and any(i["item"] == fuel for i in l["items"])]
    groups = FL.groups_by_capacity(gens, each, tl["pipe"]["rate"])
    yw, ports = 2.0, []
    for gi, grp in enumerate(groups):
        zh = LANE_Z + 3.0 + 1.5 * gi
        hid, win, q = f"FUEL-HDR-{gi + 1}", f"FUEL-IN-{gi + 1}", each * len(grp)
        hp = ctx.pipe(q)
        xe = grp[-1]["pipeIn"][0]["x"]
        FL.pipe(f, win, "handoff", fuel, q, [[0.5, yw, zh], [3.0, yw, zh]], ctx, tier=hp["tier"],
                **{"from": {"port": f"P-IN-FUEL-{gi + 1}"}, "to": {"pipe": hid, "at": [3.0, yw, zh]}})
        FL.pipe(f, hid, "header", fuel, q, [[3.0, yw, zh], [xe, yw, zh]], ctx, tier=hp["tier"],
                **{"from": {"pipe": win, "at": [3.0, yw, zh]}, "to": {"tag": grp[-1]["tag"], "port": 0}})
        FL.header_drops(f, hid, fuel, each, grp, yw, zh, ctx, hp["tier"])
        ports.append({"id": f"P-IN-FUEL-{gi + 1}", "dir": "in", "item": fuel, "rate": q, "mode": "pipe", "x": 0.5, "y": yw, "z": zh,
                      "link": in_l[0]["id"] if in_l else None})
    pts, attach = [], []
    for k in range(0, n, 2):
        pair = gens[k:k + 2]
        pts.append(((pair[0]["x"] + pair[-1]["x"]) / 2 if len(pair) > 1 else pair[0]["x"] + (b["w"] + 4.0) / 2, W - 2.0))
        attach.append([g["tag"] for g in pair])
    ids = poles_chain(f, pts, "PP-P", attach)
    f["power"]["poles"].append({"id": "PP-EXPORT", "x": L - 2.0, "y": W - 2.0, "z": 0.0, "export": True})
    f["power"]["lines"].append([ids[-1], "PP-EXPORT"])
    produced = n * prod
    f["powerMW"] = 0.0
    f["zones"] = [{"kind": "process", "label": f"{n}x {b['name']} @ 100% ({produced} MW, {each * n:g} m3/min {fuel})", "x0": x0, "x1": cur, "y0": 10.0, "y1": 10.0 + b["l"], "row": 1}]
    ports.append({"id": "P-OUT-POWER", "dir": "out", "item": None, "rate": produced, "mode": "power", "x": L - 2.0, "y": W - 2.0, "z": 0.0, "link": None})
    facility = {"ports": ports, "power": {"producedMW": produced, "consumedMW": 0.0, "exportMW": produced}, "storage": [],
                "handPlaced": [{"tag": g["tag"], "class": g["class"], "reason": g["reason"]} for g in gens if g.get("handPlaced")],
                "fuel": {"item": fuel, "perMin": each * n, "headers": len(groups), "pipeTier": "+".join(sorted({p_["tier"] for p_ in f["pipes"] if p_["kind"] == "header"}))}}
    return finish(site, "power", f"{site['id']} fuel power plant: {n} generators, {produced} MW", L, W, H, f, facility, ctx, designer)


def power_plant(site, links, ctx, designer):
    gd, tl = ctx.gd, ctx.tl
    if site.get("fuelFluid"):
        return fuel_power_plant(site, links, ctx, designer)
    gen = site["generator"]; n = site["count"]; b = B[gen]
    fuel = gd["buildings"][gen]["fuels"][0]
    coal_each, water_each = fuel["fuel"]["perMinute"], fuel["supplemental"]["perMinute"]
    P = b["w"] + 4.0
    x0 = 8.0
    S = DES.get(designer or "Mk1", 32.0)
    xsg, cur = [], x0
    for k in range(n):   # 4 m between generators, none across a tile cut
        lo = clear_of_edges(cur + 2.0, b["w"], S, 2.0)   # 2 m: header junctions and splitters at the ports stay off the cut
        xsg.append(lo + b["w"] / 2); cur = lo + b["w"] + 2.0
    L = ceil8(cur + 6.0)
    yc = 8.0 + b["l"] / 2
    W = ceil8(8.0 + b["l"] + 6.0)
    H = b["h"] + 2.0
    f = new_floor("Generator hall", L, W, H, 3.0)
    gens = []
    gmin = B.get(gen, {}).get("designer", {}).get("min")
    # e.g. a 36 m generator in a 32 m Mk1 cube; with no designer at all the plan is still cut to Mk1-size tiles
    hand = RANK.get(gmin, 0) > RANK[designer or "Mk1"]
    for k in range(n):
        m = mk(f"CG-{101 + k}", gen, xsg[k], yc, 180, fuel=name_of(gd, fuel["fuel"]["itemClassName"]), clock=1.0,
               powerMW=-gd["buildings"][gen]["powerProduction"], item=None,
               **({"handPlaced": True, "onSlab": True, "reason": f"needs the {gmin} designer (have {designer or 'none'}): place on the slab by hand"} if hand else {}))
        f["machines"].append(m); gens.append(m)
    # coal header: intake at the west edge, overhead lane, splitter + connector + drop at every generator
    zc = LANE_Z + 1.0
    yl = 4.0
    xs = [g["in"][0]["x"] for g in gens]
    belt(f, "COAL-INTAKE", "intake", "Coal", coal_each * n, [[0.5, yl, zc], [2.0, yl, zc]], ctx)
    belt(f, "COAL-HDR", "lane-in", "Coal", coal_each * n, [[2.0, yl, zc], [xs[-1], yl, zc]], ctx, stream="COAL-INTAKE")
    for g in gens:
        p = g["in"][0]
        f["nodes"].append({"kind": "splitter", "x": p["x"], "y": yl, "z": zc, "lane": "COAL-HDR", "machine": g["tag"], "port": 0})
        belt(f, f"COAL-HDR-{g['tag']}", "connector", "Coal", coal_each, [[p["x"], yl, zc], [p["x"], p["y"], zc]], ctx, stream="COAL-INTAKE")
        f["lifts"].append({"kind": "drop", "x": p["x"], "y": p["y"], "z0": PORT_Z, "z1": zc, "dir": "down", "tier": ctx.tier(coal_each), "machine": g["tag"], "port": 0, "item": "Coal"})
    f["nodes"][-1]["kind"] = "end"   # the last generator takes the lane end directly
    # water headers: groups by pipe capacity, one header per group at its own height (fluid.py: headers, Cross junctions,
    # drops, hand-placed extractors with their mains and terrain manifold, the pump rule)
    # the top unlocked pipe sets how many generators one header can feed; each header then takes its tier by need
    groups = FL.groups_by_capacity(gens, water_each, tl["pipe"]["rate"])
    yw = 2.0
    pumps = []
    extractors = []
    for gi, grp in enumerate(groups):
        zh = LANE_Z + 3.0 + 1.5 * gi
        hid = f"WATER-HDR-{gi + 1}"
        q = water_each * len(grp)
        hp = ctx.pipe(q)   # header tier by need
        xe = grp[-1]["pipeIn"][0]["x"]
        win = f"WATER-IN-{gi + 1}"
        FL.pipe(f, win, "handoff", "Water", q, [[0.5, yw, zh], [3.0, yw, zh]], ctx, tier=hp["tier"],
                **{"from": {"port": f"P-WATER-{gi + 1}"}, "to": {"pipe": hid, "at": [3.0, yw, zh]}})
        FL.pipe(f, hid, "header", "Water", q, [[3.0, yw, zh], [xe, yw, zh]], ctx, tier=hp["tier"],
                **{"from": {"pipe": win, "at": [3.0, yw, zh]}, "to": {"tag": grp[-1]["tag"], "port": 0}})
        FL.header_drops(f, hid, "Water", water_each, grp, yw, zh, ctx, hp["tier"])
        # hand-placed water extractors west of the slab, feeding this header through a hand-routed main
        k = FL.extractor_count(gd, q)
        n0 = len(extractors)
        zx = B[FL.WATER_X]["pipe"]["out"][0][2]             # the extractors' connectors (on open water at slab level)
        chain = FL.pump_chain(tl["pumps"], zh - zx)         # [] when the source head covers the rise
        if chain is None:
            ctx.issues.append(f"tier: a {zh - zx:.1f} m rise needs a pump and none is unlocked")
        zm = zh if not chain else zx                        # with pumps the mains merge at the foot and one feed climbs
        extractors += FL.hand_extractors(f, ctx, mk, q, k, lambda j: (-14.0 - 22.0 * ((n0 + j) // 3), 10.0 + 22.0 * ((n0 + j) % 3)),
                                         lambda j, po: [[po["x"], yw, po["z"]], [-3.0, yw, po["z"]]] + ([[-3.0, yw, zh]] if not chain else []),
                                         f"WX-MANIFOLD-{gi + 1}", start=101 + n0)
        # the mains merge on the terrain (Cross junctions, 3 in / 1 out each, chained) and one hand-routed feed meets the
        # blueprint's open pipe end at the slab edge; pumps (hand-placed) stand on the feed's climb
        FL.terrain_manifold(f, f"WX-MANIFOLD-{gi + 1}", -3.0, yw, zm, hp["tier"], k)
        fpts = [[-3.0, yw, zm]] + ([[-3.0, yw, zh]] if chain else []) + [[0.5, yw, zh]]
        FL.pipe(f, f"WATER-FEED-{gi + 1}", "handoff", "Water", q, fpts, ctx, tier=hp["tier"], handRouted=True,
                **{"from": {"node": f"WX-MANIFOLD-{gi + 1}"}, "to": {"pipe": win, "at": [0.5, yw, zh]}})
        pumps += FL.place_pumps(ctx, fpts, zx, chain, f"WATER-FEED-{gi + 1}", start=101 + len(pumps), handPlaced=True,
                                note="on the hand-routed feed's climb (Pump Mk1 / Mk2 are placed by hand)")
    f["fluidNodes"].extend(pumps)
    # power: a pole between every two generators on the north aisle, export at the east end
    pts, attach = [], []
    for k in range(0, n, 2):
        pair = gens[k:k + 2]
        pts.append(((pair[0]["x"] + pair[-1]["x"]) / 2 if len(pair) > 1 else pair[0]["x"] + P / 2, W - 2.0))
        attach.append([g["tag"] for g in pair])
    ids = poles_chain(f, pts, "PP-P", attach)
    f["power"]["poles"].append({"id": "PP-EXPORT", "x": L - 2.0, "y": W - 2.0, "z": 0.0, "export": True})
    f["power"]["lines"].append([ids[-1], "PP-EXPORT"])
    produced = n * gd["buildings"][gen]["powerProduction"]
    consumed = round(sum(m["powerMW"] for m in extractors) + sum(p_.get("powerMW", 0) for p_ in pumps), 1)
    f["powerMW"] = consumed
    for g in gens if techlevel.signs_ok(tl) else []:   # label signs only with the Label Sign Bundle (AWESOME shop)
        f["signs"].append({"x": g["x"], "y": g["y"] - b["l"] / 2 - 0.5, "z": 3.0, "yaw": 180, "text": g["tag"], "label": f"{b['name'].upper()} {gd['buildings'][gen]['powerProduction']} MW"})
    f["zones"] = [{"kind": "process", "label": f"{n}x {b['name']} @ 100% ({produced} MW)", "x0": x0, "x1": cur, "y0": 8.0, "y1": 8.0 + b["l"], "row": 1},
                  {"kind": "intake", "label": "Water intake: extractors placed by hand on open water", "x0": -36.0, "x1": 0.0, "y0": 0.0, "y1": W, "row": 0}]
    ports = [{"id": "P-IN-COAL", "dir": "in", "item": "Coal", "rate": coal_each * n, "mode": link_mode(links, site["id"], "Coal", "in"), "x": 0.5, "y": yl, "z": zc, "link": link_id(links, site["id"], "Coal", "in")},
             {"id": "P-OUT-POWER", "dir": "out", "item": None, "rate": produced - consumed, "mode": "power", "x": L - 2.0, "y": W - 2.0, "z": 0.0, "link": None}]
    ports += [{"id": f"P-WATER-{gi + 1}", "dir": "in", "item": "Water", "rate": water_each * len(grp), "mode": "pipe", "x": 0.5, "y": yw, "z": LANE_Z + 3.0 + 1.5 * gi, "link": "hand-routed from the extractors"} for gi, grp in enumerate(groups)]
    facility = {"ports": ports, "power": {"producedMW": produced, "consumedMW": consumed, "exportMW": round(produced - consumed, 1)}, "storage": [],
                "handPlaced": [{"tag": m["tag"], "class": m["class"], "reason": m["reason"]} for m in extractors + [g for g in gens if g.get("handPlaced")]]
                + [{"tag": p_["id"], "class": p_["class"], "reason": p_["note"]} for p_ in pumps],
                "water": {"perMin": water_each * n, "extractors": len(extractors), "headers": len(groups), "pipeTier": "+".join(sorted({p_["tier"] for p_ in f["pipes"] if p_["kind"] == "header"})),
                          "pumps": len(pumps)}}
    if not site["water"].get("confirmed"):
        ctx.issues.append("assumption: open water within reach of the west edge (extractors are hand-placed); confirm on the map")
    return finish(site, "power", f"{site['id']} coal power plant: {n} generators, {produced} MW", L, W, H, f, facility, ctx, designer)


def name_of(gd, cls):
    return (gd["items"].get(cls) or gd.get("resources", {}).get(cls) or {}).get("displayName", cls)


def link_of(links, sid, item, d):
    for l in links:
        if (l["to"] if d == "in" else l["from"]) == sid and any(i["item"] == item for i in l["items"]):
            return l
    return None


def link_mode(links, sid, item, d):
    l = link_of(links, sid, item, d)
    return l["mode"] if l else "belt"


def link_id(links, sid, item, d):
    l = link_of(links, sid, item, d)
    return l["id"] if l else None


# ---------------------------------------------------------------- storage hub (central station)
def storage_hub(site, links, ctx, designer, buffer_min=60.0):
    gd, tl = ctx.gd, ctx.tl
    items_meta = {v["displayName"]: k for k, v in {**gd.get("resources", {}), **gd["items"]}.items()}
    stack = lambda nm: ({**gd.get("resources", {}), **gd["items"]}.get(items_meta.get(nm), {}) or {}).get("stackSize") or 100
    cont = "Build_StorageContainerMk2_C" if "Build_StorageContainerMk2_C" in tl["buildings"] else "Build_StorageContainerMk1_C"
    cb = B[cont]
    maxr = ctx.max_rate()
    # docks: one per (link, item) for vehicles (single-item loads unless Smart Splitters), belts per item. With Smart
    # Splitters every train and truck dock is in the standard terminal T-1 beside the warehouse (docs/13 principles 3, 5):
    # it unloads mixed loads onto a sort line that drops each item on its bay's intake belt, and loads from the bays'
    # dispatch belts; the warehouse itself only has belt ports, so its length does not grow with the vehicle routes.
    terminal = "Build_ConveyorAttachmentSplitterSmart_C" in tl["buildings"]
    inb, outb = defaultdict(list), defaultdict(list)
    for l in links:
        if "HUB" not in (l["from"], l["to"]):
            continue
        d = "in" if l["to"] == "HUB" else "out"
        if l["mode"] == "belt" and not l.get("mixed"):
            for bl in l.get("belts", []):
                rate = next(i["rate"] for i in l["items"] if i["item"] == bl["item"])
                tot = sum(x["count"] * x["rate"] for x in l["belts"] if x["item"] == bl["item"])
                for c in range(bl["count"]):
                    (inb if d == "in" else outb)[bl["item"]].append({"link": l["id"], "mode": "belt", "rate": rate * bl["rate"] / tot, "peer": l["to"] if d == "out" else l["from"]})
        else:
            for it in l["items"]:
                (inb if d == "in" else outb)[it["item"]].append({"link": l["id"], "mode": l["mode"], "rate": it["rate"], "peer": l["to"] if d == "out" else l["from"],
                                                                 "mixed": len(l["items"]) > 1, "terminal": terminal or l["mode"] == "belt",
                                                                 "via": "collector belt" if l["mode"] == "belt" else l["mode"]})
    deliver = {k: v.get("deliver", 0.0) for k, v in site["items"].items()}
    names = sorted(set(inb) | set(outb) | {k for k, v in deliver.items() if v})
    # bays: split an item into several bays when its flow needs more than one belt of the highest tier
    bays = []
    for it in names:
        rin = sum(d["rate"] for d in inb[it]); rout = sum(d["rate"] for d in outb[it])
        k = max(1, math.ceil(max(rin, rout) / (maxr * 2) - 1e-9))   # up to 2 lanes per bay
        for j in range(k):
            bays.append({"item": it, "in": [d for n_, d in enumerate(inb[it]) if n_ % k == j], "out": [d for n_, d in enumerate(outb[it]) if n_ % k == j],
                         "deliver": deliver.get(it, 0.0) / k, "part": f"{j + 1}/{k}" if k > 1 else ""})
    # dock geometry: stations sit south (inbound) / north (outbound) of their bay, belt docks are edge handoffs
    TS = B["Build_TruckStation_C"]
    S = DES.get(designer or "Mk1", 32.0)
    # the bay band (collector .. dispatcher, 12 m + one container) sits inside one tile row, the station strips too
    stations = any(d["mode"] != "belt" and not d.get("terminal") for ds in (inb, outb) for v in ds.values() for d in v)
    # without station strips (every vehicle dock in the terminal) the bay band starts at the south edge: a long, narrow
    # warehouse along the track
    y_bay0 = clear_of_edges((26.0 if stations else 4.0) - 0.5, 12.0 + cb["l"] + 2.0, S, 0.5) + 0.5
    y_in_strip = y_bay0
    y_col, y_dist = y_bay0 + 1.0, y_bay0 + 4.0
    y_cont = round(y_dist + 1.0 + LIFT_OUT + cb["l"] / 2, 3)
    y_gath = y_cont + cb["l"] / 2 + LIFT_OUT + 1.0
    y_disp = y_gath + 3.0
    y_out_strip = y_disp + 3.0
    # outbound stations: south face; the span includes the 3 m approach zone where their input lifts stand
    y_st_out = clear_of_edges(y_out_strip + 2.0 - 3.0, TS["l"] + 3.0, S, 1.0) + 3.0
    W = ceil8(y_st_out + TS["l"] + 1.0) if stations else ceil8(y_out_strip + 2.0)
    f = new_floor("Central storage and transfer", 1.0, 1.0, max(12.0, TS["h"] + 2.0), y_bay0 + 2.0)
    x = 8.0
    storage, ports = [], []
    station_n = 0
    for bi, bay in enumerate(bays):
        it = bay["item"]
        rin = sum(d["rate"] for d in bay["in"]); rout = sum(d["rate"] for d in bay["out"])
        flow = max(rin, rout, bay["deliver"])
        buf = buffer_min * flow if (rout or rin) else 120.0 * bay["deliver"]
        if bay["deliver"]:
            buf = max(buf, 120.0 * bay["deliver"])
        nc = max(1, math.ceil(buf / (cb["slots"] * stack(it)) - 1e-9))
        nc = max(nc, min(2, math.ceil(max(rin, rout) / maxr - 1e-9)))   # a second lane needs containers of its own
        if nc > 8:
            ctx.issues.append(f"storage: {it} bay capped at 8 containers ({8 * cb['slots'] * stack(it):.0f} items, {8 * cb['slots'] * stack(it) / max(flow, 1e-9):.0f} min)")
            nc = 8
        pitch = cb["w"] + 2.0
        belty = lambda d: d["mode"] == "belt" or d.get("terminal")   # a belt port: a feeder belt, or a belt from the terminal
        n_st_in = sum(1 for d in bay["in"] if not belty(d))
        n_st_out = sum(1 for d in bay["out"] if not belty(d))
        n_belt_in = sum(1 for d in bay["in"] if belty(d))
        n_belt_out = sum(1 for d in bay["out"] if belty(d))
        width = max(nc * pitch + 4.0, n_st_in * (TS["w"] + 2.0) + n_belt_in * 2.0 + 4.0, n_st_out * (TS["w"] + 2.0) + n_belt_out * 2.0 + 4.0, 12.0)
        x0 = clear_of_edges(x, 4.0, S, 1.0)          # the west U-turns stand at x0 + 1.5 .. x0 + 2.5
        tagb = f"ST-{101 + bi}"
        cs = []
        cur = x0 + 3.0 + (pitch - cb["w"]) / 2
        for c in range(nc):
            lo = clear_of_edges(cur, cb["w"], S, 1.5)
            m = mk(f"{tagb}{chr(65 + c)}", cont, lo + cb["w"] / 2, y_cont, 0, item=it)
            f["machines"].append(m); cs.append(m)
            cur = lo + cb["w"] + 2.0
        x1 = max(x0 + width, cur + 2.0)
        lane_in, lane_out = f"{tagb}-IN", f"{tagb}-OUT"
        nports = 1   # v1 uses the lower (z 1) port of each container; the stacked upper ports stay spare
        zl = lambda j: LANE_Z + 1.5 * j            # lane j runs 1.5 m above lane j-1 (no crossings)

        def assign(units, nl):
            """Greedy: biggest first onto the lane with the least load."""
            load = [0.0] * nl; out = []
            for u in sorted(units, key=lambda u: -u[1]):
                j = min(range(nl), key=lambda j: load[j]); load[j] += u[1]; out.append((j,) + tuple(u))
            for j in range(nl):
                if load[j] > maxr + 1e-6:
                    ctx.issues.append(f"tier: {tagb} lane {j + 1} carries {load[j]:g}/min, more than {ctx.tiers[-1][0]}")
            return out, load
        # inbound: feeders (station outputs or edge belts) go north and merge into their lane's collector (east -> west),
        # which turns at the bay's west end into the distributor (west -> east) with a splitter per container input
        feeders = []
        fx = x0 + 4.0
        for d in bay["in"]:
            if belty(d):
                fx = clear_of_edges(fx, 0.0, S, 1.5)
                feeders.append({"x": fx, "rate": d["rate"], "d": d, "src": None}); fx += 2.0
            else:
                n_st = max(1, math.ceil(d["rate"] / maxr - 1e-9))
                for q in range(n_st):
                    station_n += 1
                    lo = clear_of_edges(fx, TS["w"], S, 1.0)
                    cx = lo + TS["w"] / 2
                    st = mk(f"TS-{100 + station_n}", "Build_TruckStation_C", cx, 1.0 + TS["l"] / 2, 180,
                            item=it, dock={"mode": d["mode"], "side": "S", "load": False, "link": d["link"], "peer": d["peer"]}, powerMW=20.0)
                    if d["mode"] != "truck":
                        ctx.issues.append(f"dock: {d['link']} is {d['mode']}; v1 draws a truck-station footprint as a placeholder for the {d['mode']} dock")
                    if d.get("mixed"):
                        ctx.issues.append(f"dock: {d['link']} is a mixed load; sorting needs Smart Splitters (MAM)")
                    f["machines"].append(st)
                    o = next(p for p in st["out"] if p["z"] < 2)   # lower cargo output
                    feeders.append({"x": o["x"], "y": o["y"], "rate": d["rate"] / n_st, "d": d, "src": st})
                    ports.append({"id": f"P-IN-{st['tag']}", "dir": "in", "item": it, "rate": round(d["rate"] / n_st, 3), "mode": d["mode"], "x": cx, "y": 0.0, "z": 0.0, "link": d["link"]})
                    fx = lo + TS["w"] + 2.0
        x1 = max(x1, fx + 2.0)
        if feeders:
            nl = min(2, max(1, math.ceil(rin / maxr - 1e-9)))
            fa, load = assign([(k_, fd["rate"]) for k_, fd in enumerate(feeders)], nl)
            lanes = defaultdict(list)
            for j, k_, r in fa:
                fd = feeders[k_]; z = zl(j)
                bid = f"{tagb}-F{k_ + 1}"
                if fd["src"] is None:
                    belt(f, bid, "intake", it, r, [[fd["x"], 0.5, z], [fd["x"], y_col, z]], ctx, link=fd["d"]["link"])
                    ports.append({"id": f"P-IN-{bid}", "dir": "in", "item": it, "rate": round(r, 3), "mode": "belt", "x": fd["x"], "y": 0.5, "z": z, "link": fd["d"]["link"],
                                  **({"terminal": fd["d"]["via"]} if fd["d"].get("terminal") else {})})
                else:
                    f["lifts"].append({"kind": "rise", "x": fd["x"], "y": fd["y"], "z0": PORT_Z, "z1": z, "dir": "up", "tier": ctx.tier(r), "machine": fd["src"]["tag"], "port": 0, "item": it})
                    belt(f, bid, "connector", it, r, [[fd["x"], fd["y"], z], [fd["x"], y_col, z]], ctx, link=fd["d"]["link"])
                lanes[j].append((fd["x"], r, bid))
            for j, fl in sorted(lanes.items()):
                z = zl(j); lid = f"{lane_in}{j + 1}"
                xs_f = sorted(x_ for x_, _, _ in fl)
                xa = x0 + 1.5 + 1.0 * j
                cs_j = cs if nports > 1 else cs[j::nl]          # Mk2: lane j feeds input j of every container; Mk1: its own containers
                ports_j = [c["in"][j if nports > 1 else 0] for c in cs_j]
                belt(f, lid, "lane-in", it, load[j], [[xs_f[-1], y_col, z], [xa, y_col, z], [xa, y_dist, z], [ports_j[-1]["x"], y_dist, z]], ctx, stream=lane_in)
                for x_, r, bid in fl:
                    if abs(x_ - xs_f[-1]) > 1e-6:
                        f["nodes"].append({"kind": "merger", "x": x_, "y": y_col, "z": z, "lane": lid, "feeder": bid})
                for c, p in zip(cs_j, ports_j):
                    pj = j if nports > 1 else 0
                    f["nodes"].append({"kind": "splitter" if c is not cs_j[-1] else "end", "x": p["x"], "y": y_dist, "z": z, "lane": lid, "machine": c["tag"], "port": pj})
                    belt(f, f"{lid}-{c['tag']}", "connector", it, load[j] / len(cs_j), [[p["x"], y_dist, z], [p["x"], p["y"], z]], ctx, stream=lane_in)
                    f["lifts"].append({"kind": "drop", "x": p["x"], "y": p["y"], "z0": PORT_Z, "z1": z, "dir": "down", "tier": ctx.tier(load[j] / len(cs_j)), "machine": c["tag"], "port": pj, "item": it})
        # outbound: a rise and merger per container output onto its lane's gatherer (west -> east), U-turn into the
        # dispatcher (east -> west) with a splitter per outbound dock
        if bay["out"]:
            docks = []
            dx = x0 + 4.0
            for d in bay["out"]:
                if belty(d):
                    dx = clear_of_edges(dx, 0.0, S, 1.5)
                    docks.append({"x": dx, "rate": d["rate"], "d": d, "dst": None}); dx += 2.0
                else:
                    n_st = max(1, math.ceil(d["rate"] / maxr - 1e-9))
                    for q in range(n_st):
                        station_n += 1
                        lo = clear_of_edges(dx, TS["w"], S, 1.0)
                        cx = lo + TS["w"] / 2
                        st = mk(f"TS-{100 + station_n}", "Build_TruckStation_C", cx, y_st_out + TS["l"] / 2, 0, item=it,
                                dock={"mode": d["mode"], "side": "N", "load": True, "link": d["link"], "peer": d["peer"]}, powerMW=20.0)
                        f["machines"].append(st)
                        cargo = [p for k_, p in enumerate(st["in"]) if k_ != TS.get("fuelInput", 0) and p["z"] < 2]
                        p = cargo[0]
                        docks.append({"x": p["x"], "y": p["y"], "rate": d["rate"] / n_st, "d": d, "dst": st})
                        ports.append({"id": f"P-OUT-{st['tag']}", "dir": "out", "item": it, "rate": round(d["rate"] / n_st, 3), "mode": d["mode"], "x": cx, "y": W, "z": 0.0, "link": d["link"]})
                        dx = cx + TS["w"] / 2 + 2.0
            x1 = max(x1, dx + 2.0)
            nl = min(2, max(1, math.ceil(rout / maxr - 1e-9)))
            da, load = assign([(k_, dk["rate"]) for k_, dk in enumerate(docks)], nl)
            lanes = defaultdict(list)
            for j, k_, r in da:
                dk = docks[k_]; z = zl(j); bid = f"{tagb}-D{k_ + 1}"
                if dk["dst"] is None:
                    belt(f, bid, "dispatch", it, r, [[dk["x"], y_disp, z], [dk["x"], W - 0.5, z]], ctx, link=dk["d"]["link"])
                    ports.append({"id": f"P-OUT-{bid}", "dir": "out", "item": it, "rate": round(r, 3), "mode": "belt", "x": dk["x"], "y": W - 0.5, "z": z, "link": dk["d"]["link"],
                                  **({"terminal": dk["d"]["via"]} if dk["d"].get("terminal") else {})})
                else:
                    belt(f, bid, "connector", it, r, [[dk["x"], y_disp, z], [dk["x"], dk["y"], z]], ctx, link=dk["d"]["link"])
                    f["lifts"].append({"kind": "drop", "x": dk["x"], "y": dk["y"], "z0": PORT_Z, "z1": z, "dir": "down", "tier": ctx.tier(r), "machine": dk["dst"]["tag"], "port": 1, "item": it})
                lanes[j].append((dk["x"], r, bid))
            for j, dl in sorted(lanes.items()):
                z = zl(j); lid = f"{lane_out}{j + 1}"
                cs_j = cs if nports > 1 else cs[j::nl]
                pj = j if nports > 1 else 0
                ports_j = [c["out"][pj] for c in cs_j]
                for c, p in zip(cs_j, ports_j):
                    f["lifts"].append({"kind": "rise", "x": p["x"], "y": p["y"], "z0": PORT_Z, "z1": z, "dir": "up", "tier": ctx.tier(load[j] / len(cs_j)), "machine": c["tag"], "port": pj, "item": it})
                    belt(f, f"{lid}-{c['tag']}", "connector", it, load[j] / len(cs_j), [[p["x"], p["y"], z], [p["x"], y_gath, z]], ctx, stream=lane_out)
                    if c is not cs_j[0]:
                        f["nodes"].append({"kind": "merger", "x": p["x"], "y": y_gath, "z": z, "lane": lid, "machine": c["tag"], "port": pj})
                xo = sorted(x_ for x_, _, _ in dl)
                xb = clear_of_edges(max(x1 - 1.5 - 1.0 * j, xo[-1] + 1.5, ports_j[-1]["x"] + 1.5), 0.0, S, 1.25)
                belt(f, lid, "lane-out", it, load[j], [[ports_j[0]["x"], y_gath, z], [xb, y_gath, z], [xb, y_disp, z], [xo[0], y_disp, z]], ctx, stream=lane_out)
                for x_, r, bid in dl:
                    if abs(x_ - xo[0]) > 1e-6:
                        f["nodes"].append({"kind": "splitter", "x": x_, "y": y_disp, "z": z, "lane": lid, "feeder": bid})
        cap = nc * cb["slots"] * stack(it)
        storage.append({"tag": tagb, "item": it, "part": bay["part"], "containers": nc, "class": cont, "slots": nc * cb["slots"], "stack": stack(it),
                        "capacityItems": cap, "inRate": round(rin, 3), "outRate": round(rout, 3), "deliverRate": round(bay["deliver"], 3),
                        "bufferMin": round(cap / max(flow, 1e-9), 1), "inDocks": [d["link"] for d in bay["in"]], "outDocks": [d["link"] for d in bay["out"]]})
        f["zones"].append({"kind": "storage", "label": f"{tagb} {it}{' ' + bay['part'] if bay['part'] else ''}: {nc}x {cb['name']}, in {rin:g} / out {rout:g}/min",
                           "x0": x0, "x1": x1, "y0": y_bay0, "y1": y_out_strip, "row": bi + 1})
        if techlevel.signs_ok(tl):
            f["signs"].append({"x": x0 + 1.0, "y": y_cont, "z": 3.0, "yaw": 270, "text": tagb, "label": f"{it.upper()} {cap:.0f}"})
        x = x1 + 4.0
    L = ceil8(x + 4.0)
    f["slab"]["tiles"] = [[xx + 4.0, yy + 4.0] for xx in range(0, int(L), 8) for yy in range(0, int(W), 8)]
    # power: one Mk1 chain along the bay band (two stations or containers per pole is not needed: containers draw no power)
    powered = [m for m in f["machines"] if m.get("powerMW")]
    pts, attach = [], []
    for k in range(0, len(powered), 2):
        pair = powered[k:k + 2]
        pts.append((sum(m["x"] for m in pair) / len(pair), y_out_strip - 1.5 if pair[0]["dock"]["side"] == "N" else y_bay0 - 1.5))
        attach.append([m["tag"] for m in pair])
    if pts:
        poles_chain(f, pts, "HB-P", attach)
    f["power"]["poles"].append({"id": "HB-GRID", "x": 2.0, "y": y_bay0 - 1.5, "z": 0.0, "import": True})
    if pts:
        f["power"]["lines"].append(["HB-GRID", "HB-P01"])
    f["powerMW"] = round(sum(m["powerMW"] for m in powered), 1)
    # the terminal (T-1): its stations and platforms are on the links; here its sorters and mergers, placed by hand for now
    tports = [p_ for p_ in ports if p_.get("terminal")]
    hand = [{"tag": f"T1-S{k + 1:02d}", "class": "Build_ConveyorAttachmentSplitterSmart_C" if p_["dir"] == "in" else "Build_ConveyorAttachmentMerger_C",
             "reason": f"terminal T-1: {'sorts' if p_['dir'] == 'in' else 'merges'} {p_['item']} {'off' if p_['dir'] == 'in' else 'onto'} the {p_['terminal']} line ({p_['link']})"}
            for k, p_ in enumerate(tports)]
    term = {"standard": "T-1", "links": sorted({p_["link"] for p_ in tports}), "sorters": sum(1 for p_ in tports if p_["dir"] == "in"),
            "mergers": sum(1 for p_ in tports if p_["dir"] == "out"),
            "note": "beside the warehouse's south (in) and north (out) edges; stations and platforms are costed on the links"} if tports else None
    facility = {"ports": ports + [{"id": "P-IN-POWER", "dir": "in", "item": None, "rate": f["powerMW"], "mode": "power", "x": 2.0, "y": y_bay0 - 1.5, "z": 0.0, "link": None}],
                "power": {"producedMW": 0.0, "consumedMW": f["powerMW"], "exportMW": -f["powerMW"]}, "storage": storage, "handPlaced": hand, "terminal": term,
                "docks": {"stations": station_n, "beltIntakes": sum(1 for p in ports if p["dir"] == "in" and p["mode"] == "belt"),
                          "beltDispatch": sum(1 for p in ports if p["dir"] == "out" and p["mode"] == "belt")}}
    return finish(site, "storage", f"{site['id']} central storage and transfer station: {len(bays)} bays", L, W, f["height"], f, facility, ctx, designer)


# ---------------------------------------------------------------- outpost
def oil_outpost(site, links, ctx, designer):
    """Oil extractors placed by hand on the nodes, each with a hand-routed pipe to a Cross junction on a 16 m pad, and
    one dispatch pipe per link pipe to the outbound port (the master plan's pipe link)."""
    gd, tl = ctx.gd, ctx.tl
    nodes = site["nodes"]
    out_links = [l for l in links if l["from"] == site["id"]]
    xs = [n["x"] for n in nodes]; ys = [-n["y"] for n in nodes]
    ox, oy = min(xs) - 24.0, min(ys) - 48.0
    pad_x0 = max(0.0, math.floor(((sum(xs) / len(xs)) - ox - 8.0) / 8) * 8); pad_y0 = 0.0
    L = ceil8(max(xs) - ox + 24.0); W = ceil8(max(ys) - oy + 24.0)
    f = new_floor("Oil outpost", L, W, 10.0, pad_y0 + 4.0)
    f["slab"]["tiles"] = [[pad_x0 + i * 8 + 4, pad_y0 + j * 8 + 4] for i in range(2) for j in range(2)]
    f["door"] = {"x": pad_x0, "y": pad_y0 + 4.0, "landing": "west"}
    exts = []
    for k, n in enumerate(nodes):
        cls = n.get("minerClass") or "Build_OilPump_C"
        m = mk(f"OX-{101 + k}", cls, n["x"] - ox, -n["y"] - oy, 0, handPlaced=True, reason="Oil Extractors cannot be in blueprints: place on the node",
               node=n["id"], item=n["item"], purity=n["purity"], clock=n["clock"], rate=n["rate"], tier=n.get("miner"), fluid=n["item"],
               powerMW=(gd["buildings"][cls].get("powerConsumption") or 40) * n["clock"] ** 1.321928, worldZ=n["z"])
        f["machines"].append(m); exts.append(m)
    it = nodes[0]["item"]
    rate = sum(m["rate"] for m in exts)
    top = tl["pipe"]["rate"] if tl.get("pipe") else 300.0
    nl = max(1, math.ceil(rate / top - 1e-9))
    load = [0.0] * nl; lane_of = {}
    for m in sorted(exts, key=lambda m: -m["rate"]):
        j = min(range(nl), key=lambda j: load[j]); load[j] += m["rate"]; lane_of[m["tag"]] = j
    l = out_links[0] if out_links else None
    ports = []
    for j in range(nl):
        xm, ym, zp = pad_x0 + 4.0 + 4.0 * j, pad_y0 + 8.0, PORT_Z
        mid = f"OX-MANIFOLD-{j + 1}"
        mj = [m for m in exts if lane_of[m["tag"]] == j]
        FL.junction(f, xm, ym, zp, ctx.pipe(load[j])["tier"], [f"OIL-MAIN-{m['tag']}" for m in mj] + [f"OIL-OUT-{j + 1}"], id=mid)
        for m in mj:
            po = m["pipeOut"][0]
            FL.pipe(f, f"OIL-MAIN-{m['tag']}", "handoff", it, m["rate"], [[po["face"][0], po["face"][1], po["z"]], [po["x"], po["y"], po["z"]], [xm, po["y"], zp], [xm, ym, zp]], ctx,
                    handRouted=True, note="follow the terrain from the node to the pad", **{"from": {"tag": m["tag"], "port": 0}, "to": {"node": mid}})
        xe = pad_x0 + 16.0
        FL.pipe(f, f"OIL-OUT-{j + 1}", "dispatch", it, load[j], [[xm, ym, zp], [xm, pad_y0 + 12.0 + j, zp], [xe, pad_y0 + 12.0 + j, zp]], ctx,
                link=l["id"] if l else None, **{"from": {"node": mid}, "to": {"port": f"P-OUT-OIL-{j + 1}"}})
        ports.append({"id": f"P-OUT-OIL-{j + 1}", "dir": "out", "item": it, "rate": load[j], "mode": "pipe", "x": xe, "y": pad_y0 + 12.0 + j, "z": zp, "link": l["id"] if l else None})
        if len(mj) > 3:
            ctx.issues.append(f"{mid}: {len(mj)} mains meet one Cross junction (3 in): chain junctions by hand")
    f["power"]["poles"].append({"id": "OP-GRID", "x": pad_x0 + 2.0, "y": pad_y0 + 2.0, "z": 0.0, "import": True})
    for k, m in enumerate(exts):
        f["power"]["poles"].append({"id": f"OP-P{k + 1:02d}", "x": m["x"] + m["w"] / 2 + 1.5, "y": m["y"], "z": 0.0, "handPlaced": True})
        f["power"]["lines"].append([f"OP-P{k + 1:02d}", m["tag"]])
    f["powerMW"] = round(sum(m.get("powerMW", 0) for m in exts), 1)
    f["zones"] = [{"kind": "extraction", "label": f"{len(exts)}x Oil Extractor (hand-placed on the nodes)", "x0": 0.0, "x1": L, "y0": 0.0, "y1": W, "row": 0},
                  {"kind": "dock", "label": "Pipe pad (blueprint)", "x0": pad_x0, "x1": pad_x0 + 16.0, "y0": pad_y0, "y1": pad_y0 + 16.0, "row": 1}]
    dz = max(n["z"] for n in nodes) - min(n["z"] for n in nodes)
    if dz > SOURCE_HEAD_M:
        ctx.issues.append(f"terrain: the oil nodes span {dz:.0f} m in height; a main that climbs more than {SOURCE_HEAD_M:g} m needs a pump (hand-placed)")
    facility = {"ports": ports + [{"id": "P-IN-POWER", "dir": "in", "item": None, "rate": f["powerMW"], "mode": "power", "x": pad_x0 + 2.0, "y": pad_y0 + 2.0, "z": 0.0, "link": None}],
                "power": {"producedMW": 0.0, "consumedMW": f["powerMW"], "exportMW": -f["powerMW"]}, "storage": [],
                "handPlaced": [{"tag": m["tag"], "class": m["class"], "reason": m["reason"], "node": m["node"]} for m in exts],
                "origin": {"worldX": round(ox, 2), "worldY": round(-oy, 2), "note": "outpost: placed by its nodes; local x = world x - worldX, local y = worldY - world y"},
                "pad": {"x0": pad_x0, "y0": pad_y0, "x1": pad_x0 + 16.0, "y1": pad_y0 + 16.0}}
    m = finish(site, "outpost", f"{site['id']} oil outpost: {len(exts)} oil extractors", L, W, f["height"], f, facility, ctx, designer)
    m["tiles"] = [t for t in m["tiles"] if t.get("slab") or t.get("machines") or t.get("nodes") or t.get("fluidNodes") or t.get("pipes")]
    m["stats"]["tiles"]["count"] = len(m["tiles"])
    return m


def outpost(site, links, ctx, designer):
    gd, tl = ctx.gd, ctx.tl
    nodes = site["nodes"]
    if nodes and all(n.get("fluid") for n in nodes):
        return oil_outpost(site, links, ctx, designer)
    mcls = lambda n: n.get("minerClass") or tl["miner"]["class"]   # the master plan's miner by need (tier and clock per node)
    out_links = [l for l in links if l["from"] == site["id"]]
    xs = [n["x"] for n in nodes]; ys = [-n["y"] for n in nodes]   # local Y north = -world Y
    ox, oy = min(xs) - 24.0, min(ys) - 48.0          # nodes sit north of the 32 m dock pad at the south edge
    pad_x0 = max(0.0, math.floor(((sum(xs) / len(xs)) - ox - 16.0) / 8) * 8)
    pad_y0 = 0.0
    L = ceil8(max(xs) - ox + 24.0); W = ceil8(max(ys) - oy + 24.0)
    TS = B["Build_TruckStation_C"]
    S = DES.get(designer or "Mk1", 32.0)
    f = new_floor("Outpost", L, W, max(10.0, TS["h"] + 2.0), pad_y0 + 4.0)
    zmin = min(n["z"] for n in nodes); dz = max(n["z"] for n in nodes) - zmin
    f["slab"]["tiles"] = [[pad_x0 + i * 8 + 4, pad_y0 + j * 8 + 4] for i in range(4) for j in range(4)]   # 32 x 32 m dock pad
    f["door"] = {"x": pad_x0, "y": pad_y0 + 4.0, "landing": "west"}
    miners = []
    for k, n in enumerate(nodes):
        m = mk(f"MN-{101 + k}", mcls(n), n["x"] - ox, -n["y"] - oy, 0, handPlaced=True, reason="Miners cannot be in blueprints: place on the node",
               node=n["id"], item=n["item"], purity=n["purity"], clock=n["clock"], rate=n["rate"], tier=n.get("miner"),
               powerMW=(gd["buildings"][mcls(n)].get("powerConsumption") or 5) * n["clock"] ** 1.321928, worldZ=n["z"])
        if site.get("raisedDock"):
            m["z"] = n["z"] - site["z"]
        f["machines"].append(m); miners.append(m)
    # dock on the pad: a merger line along x at the pad's south edge, then the outbound dock
    yl = pad_y0 + 4.0
    by_item = defaultdict(list)
    for m in miners:
        by_item[m["item"]].append(m)
    ports = []
    xcur = pad_x0 + 2.0
    station_n = 0
    maxr = ctx.max_rate()
    TS = B["Build_TruckStation_C"]
    for it, ms in by_item.items():
        rate = sum(m["rate"] for m in ms)
        l = next((l for l in out_links if any(i["item"] == it for i in l["items"])), None)
        mode = l["mode"] if l else "belt"
        nl = max(1, math.ceil(rate / maxr - 1e-9))
        if mode != "belt" and nl > 2:
            ctx.issues.append(f"tier: {it} {rate:g}/min needs {nl} belts but a truck station has 2 cargo inputs")
        load = [0.0] * nl; lane_of = {}
        for m in sorted(ms, key=lambda m: -m["rate"]):
            j = min(range(nl), key=lambda j: load[j]); load[j] += m["rate"]; lane_of[m["tag"]] = j
        stations = []
        # lane 0 runs northmost to the nearest station; lanes further south serve stations further east and take the
        # western collectors, so no lane crosses another
        # inside a lane, west miners take slots in rising y and east miners in falling y, so no terrain run crosses
        # a taller vertical (a horizontal at y_i must not span the slot of a miner north of it)
        xc = xcur + len(ms)
        uni = lambda m: (0, m["out"][0]["y"]) if m["out"][0]["x"] < xc else (1, -m["out"][0]["y"])
        xslot = {}
        sx = xcur
        for j in reversed(range(nl)):
            for m in sorted([m for m in ms if lane_of[m["tag"]] == j], key=uni):
                sx = clear_of_edges(sx, 0.0, S, 1.25)      # mergers and stubs off the tile cuts
                xslot[m["tag"]] = sx; sx += 2.0
        for j in range(nl):
            lane = f"{site['id']}-{it.split()[0].upper()}{j + 1 if nl > 1 else ''}"
            yl_j = yl + 2.0 * (nl - 1 - j)
            mj = [m for m in ms if lane_of[m["tag"]] == j]
            xm = []
            for m in mj:
                p = m["out"][0]
                xin = xslot[m["tag"]]
                ys = yl_j + 4.0      # the blueprint's open end: the hand-routed collector from the miner joins here
                lift = m["z"] if site.get("raisedDock") else 0.0
                path = [[*p["face"][:2], PORT_Z + lift], [p["x"], p["y"], PORT_Z + lift]]
                if lift:
                    path.append([p["x"], p["y"], PORT_Z])
                path.extend([[xin, p["y"], PORT_Z], [xin, ys, PORT_Z]])
                belt(f, f"{lane}-{m['tag']}", "handoff", it, m["rate"], path, ctx,
                     handRouted=True, note=f"field lift to dock ({-lift:+.1f} m)" if lift else f"follow the terrain (nodes span {dz:.0f} m in height)", stream=lane, to={"belt": f"{lane}-{m['tag']}-IN"})
                belt(f, f"{lane}-{m['tag']}-IN", "handoff", it, m["rate"], [[xin, ys, PORT_Z], [xin, yl_j, PORT_Z]], ctx, stream=lane,
                     note=f"open end: connect the collector from {m['tag']}")
                xm.append(xin)
            xm.sort()            # the lane starts at its westernmost collector; every other one joins on a merger
            for xin in xm[1:]:
                f["nodes"].append({"kind": "merger", "x": xin, "y": yl_j, "z": PORT_Z, "lane": lane})
            if mode != "belt":   # one station per lane (v1 uses each station's lower cargo input)
                station_n += 1
                lo = clear_of_edges(sx + 2.0 + j * (TS["w"] + 2.0), TS["w"], S, 1.0)
                if j and stations:
                    lo = max(lo, clear_of_edges(stations[-1]["x"] + TS["w"] / 2 + 2.0, TS["w"], S, 1.0))
                st = mk(f"TS-{100 + station_n}", "Build_TruckStation_C", lo + TS["w"] / 2, clear_of_edges(pad_y0 + 12.0 + 2.0 * nl - 3.0, TS["l"] + 3.0, S, 1.0) + 3.0 + TS["l"] / 2, 0,
                        item=it, dock={"mode": mode, "side": "N", "load": True, "link": l["id"], "peer": l["to"]}, powerMW=20.0)
                f["machines"].append(st); stations.append(st)
                ports.append({"id": f"P-OUT-{st['tag']}", "dir": "out", "item": it, "rate": load[j], "mode": mode, "x": st["x"], "y": st["y"] + TS["l"] / 2, "z": 0.0, "link": l["id"]})
                if mode != "truck":
                    ctx.issues.append(f"dock: {l['id']} is {mode}; v1 draws a truck-station footprint as a placeholder")
            if mode == "belt":
                xe = clear_of_edges(max(pad_x0 + 30.0, sx + 2.0), 0.0, S, 1.25)
                belt(f, lane, "lane-out", it, load[j], [[xm[0], yl_j, PORT_Z], [xe, yl_j, PORT_Z]], ctx)
                belt(f, lane + "-DISPATCH", "dispatch", it, load[j], [[xe, yl_j, PORT_Z], [xe + 1.5, yl_j, PORT_Z]], ctx, link=l["id"] if l else None)
                ports.append({"id": f"P-OUT-{lane}", "dir": "out", "item": it, "rate": load[j], "mode": "belt", "x": xe + 1.5, "y": yl_j, "z": PORT_Z, "link": l["id"] if l else None})
            else:
                p = [q for k_, q in enumerate(st["in"]) if k_ != TS.get("fuelInput", 0) and q["z"] < 2][0]
                belt(f, lane, "lane-out", it, load[j], [[xm[0], yl_j, PORT_Z], [p["x"], yl_j, PORT_Z], [p["x"], p["y"], PORT_Z], [p["face"][0], p["face"][1], PORT_Z]], ctx,
                     to={"tag": st["tag"], "port": 1})
        xcur = max(sx + 4.0, (stations[-1]["x"] + TS["w"] / 2 + 4.0) if stations else 0.0)
    # power: one pole per miner (hand-placed wiring), a pad pole as the import point
    f["power"]["poles"].append({"id": "OP-GRID", "x": pad_x0 + 2.0, "y": pad_y0 + 2.0, "z": 0.0, "import": True})
    for k, m in enumerate(miners):
        f["power"]["poles"].append({"id": f"OP-P{k + 1:02d}", "x": m["x"] + m["w"] / 2 + 1.5, "y": m["y"], "z": 0.0, "handPlaced": True})
        f["power"]["lines"].append([f"OP-P{k + 1:02d}", m["tag"]])
    # dock pad: foundations under everything that goes into the blueprint (stations, lanes, nodes), on the 8 m grid
    pts = [(m["x"] - m["w"] / 2, m["y"] - m["l"] / 2) for m in f["machines"] if not m.get("handPlaced")] + \
          [(m["x"] + m["w"] / 2, m["y"] + m["l"] / 2) for m in f["machines"] if not m.get("handPlaced")] + \
          [(p_[0], p_[1]) for b_ in f["belts"] if not b_.get("handRouted") for p_ in b_["points"]] + [(pad_x0, pad_y0), (pad_x0 + 32.0, pad_y0 + 32.0)]
    gx0, gy0 = math.floor(min(p_[0] for p_ in pts) / 8) * 8, math.floor(min(p_[1] for p_ in pts) / 8) * 8
    gx1, gy1 = ceil8(max(p_[0] for p_ in pts)), ceil8(max(p_[1] for p_ in pts))
    f["slab"]["tiles"] = [[xx + 4.0, yy + 4.0] for xx in range(int(gx0), int(gx1), 8) for yy in range(int(gy0), int(gy1), 8)]
    pad_x0, pad_y0, pad_w, pad_l = gx0, gy0, gx1 - gx0, gy1 - gy0
    f["powerMW"] = round(sum(m.get("powerMW", 0) for m in f["machines"]), 1)
    mnames = ", ".join(f"{sum(1 for m in miners if m['machine'] == nm)}x {nm}" for nm in sorted({m["machine"] for m in miners}))
    f["zones"] = [{"kind": "extraction", "label": f"{mnames} (hand-placed on the nodes)", "x0": 0.0, "x1": L, "y0": 0.0, "y1": W, "row": 0},
                  {"kind": "dock", "label": "Dock pad (blueprint)", "x0": pad_x0, "x1": pad_x0 + pad_w, "y0": pad_y0, "y1": pad_y0 + pad_l, "row": 1}]
    if dz > 6:
        ctx.issues.append(f"terrain: the nodes span {dz:.0f} m in height; collector belts are hand-routed")
    facility = {"ports": ports + [{"id": "P-IN-POWER", "dir": "in", "item": None, "rate": f["powerMW"], "mode": "power", "x": pad_x0 + 2.0, "y": pad_y0 + 2.0, "z": 0.0, "link": None}],
                "power": {"producedMW": 0.0, "consumedMW": f["powerMW"], "exportMW": -f["powerMW"]}, "storage": [],
                "handPlaced": [{"tag": m["tag"], "class": m["class"], "reason": m["reason"], "node": m["node"]} for m in miners],
                "origin": {"worldX": round(ox, 2), "worldY": round(-oy, 2), "note": "outpost: placed by its nodes; local x = world x - worldX, local y = worldY - world y"},
                "pad": {"x0": pad_x0, "y0": pad_y0, "x1": pad_x0 + pad_w, "y1": pad_y0 + pad_l}}
    m = finish(site, "outpost", f"{site['id']} outpost: {len(miners)} miners", L, W, f["height"], f, facility, ctx, designer)
    # only the dock pad is blueprinted: drop tiles that hold nothing but hand-placed items and terrain
    m["tiles"] = [t for t in m["tiles"] if t.get("slab") or t.get("machines") or t.get("nodes")]
    if site.get("raisedDock"):
        # The tile rows are mirrored on placement (tile-bp.mjs). Only the dock is
        # founded. Its hand-placed miner remains outside the foundation envelope.
        y2 = min(t["y0"] for t in m["tiles"]) + max(t["y1"] for t in m["tiles"])
        wx, wy = ox + pad_x0, -oy - y2 + pad_y0
        facility["worldPad"] = {"x0": wx, "x1": wx + pad_w, "y0": wy, "y1": wy + pad_l}
    m["stats"]["tiles"]["count"] = len(m["tiles"])
    return m


# ---------------------------------------------------------------- gates
def floor_checks(model, f, ctx, tiers, basis, pump_cls, fails, warn):
    """G2 facility checks of one floor (belt, lift, pipe tiers; collisions; runs through buildings; crossings; poles)."""
    gd, tl = ctx.gd, ctx.tl
    for b in f["belts"]:
        cap = tiers.get(b["tier"])
        if cap is None or b["rate"] > cap + 1e-6:
            fails.append(f"belt {b['id']} {b['rate']:g}/min on {b['tier']} (unlocked: {', '.join(tiers)})")
    for p in f["pipes"]:
        cap = {"Mk1": 300, "Mk2": 600}.get(p["tier"], 0)
        if p["rate"] > cap + 1e-6:
            fails.append(f"pipe {p['id']} {p['rate']:g} m3/min over {p['tier']} ({cap})")
    # every belt, lift, pipe and pump tier (and miner) is in the unlock basis
    for lf in f["lifts"]:
        if lf.get("tier") not in basis["lifts"]:
            fails.append(f"lift at ({lf['x']:g}, {lf['y']:g}) is {lf.get('tier')}, not in the basis ({', '.join(sorted(basis['lifts']))})")
    for p in f["pipes"]:
        if p.get("tier") not in basis["pipes"]:
            fails.append(f"pipe {p['id']} is {p.get('tier')}, not in the basis ({', '.join(sorted(basis['pipes'])) or 'none'})")
    for n in f.get("fluidNodes", []):
        if n.get("kind") == "pump" and (n.get("class") not in pump_cls or n.get("tier") not in basis["pumps"]):
            fails.append(f"pump {n.get('class')} {n.get('tier')} is not in the basis")
        if n.get("tier") and n.get("kind") == "junction" and n["tier"] not in basis["pipes"]:
            fails.append(f"junction at ({n['x']:g}, {n['y']:g}) is {n['tier']}, not in the basis")
    for m in f["machines"]:
        if m["class"].startswith("Build_MinerMk") and m["class"] not in {t["class"] for t in tl["miners"]}:
            fails.append(f"{m['tag']} {m['machine']} is not in the basis")
    if model["meta"]["facility"]["kind"] == "power":
        fluid_fuel = "fuel" in model["facility"]   # fuel generators: fuel by pipe, no water
        for m in f["machines"]:
            if m["role"] == "generator":
                if not fluid_fuel and not any(b["id"].endswith(m["tag"]) for b in f["belts"]):
                    fails.append(f"{m['tag']} has no fuel connector")
                if not any(p["id"].endswith(m["tag"]) for p in f["pipes"]):
                    fails.append(f"{m['tag']} has no {'fuel' if fluid_fuel else 'water'} pipe")
        w = model["facility"].get("water")
        if w:
            got = sum(m["clock"] * 120.0 for m in f["machines"] if m["class"] == "Build_WaterPump_C")
            if got + 1e-6 < w["perMin"]:
                fails.append(f"water {got:g} < {w['perMin']:g} m3/min")
        fails += FL.head_check(f)     # pumps within the head before them, every network's top within the last head
    # collisions between machines (footprints, ignoring hand-placed items outside the slab)
    ms = [m for m in f["machines"]]
    for i, a in enumerate(ms):
        for b in ms[i + 1:]:
            if abs(a["x"] - b["x"]) * 2 < (a["w"] if a["yaw"] % 180 == 0 else a["l"]) + (b["w"] if b["yaw"] % 180 == 0 else b["l"]) - 1e-6 and \
               abs(a["y"] - b["y"]) * 2 < (a["l"] if a["yaw"] % 180 == 0 else a["w"]) + (b["l"] if b["yaw"] % 180 == 0 else b["w"]) - 1e-6:
                fails.append(f"collision {a['tag']} / {b['tag']}")
    # belts and pipes through buildings, and belts crossing at the same level (axis-aligned segments)
    def segs(b):
        return [(p, q) for p, q in zip(b["points"], b["points"][1:])]

    def box(m):
        w, l = (m["w"], m["l"]) if m["yaw"] % 180 == 0 else (m["l"], m["w"])
        return m["x"] - w / 2 + 0.05, m["x"] + w / 2 - 0.05, m["y"] - l / 2 + 0.05, m["y"] + l / 2 - 0.05, m["h"]
    solid = [m for m in f["machines"] if not m.get("handPlaced") or m.get("onSlab")]   # on-slab hand placements still block
    runs = [(b, "belt") for b in f["belts"] if not b.get("handRouted")] + [(p, "pipe") for p in f["pipes"] if not p.get("handRouted")]
    conn_pts = {(m["tag"], round(pt["face"][0], 2), round(pt["face"][1], 2)) for m in solid for k in ("in", "out", "pipeIn", "pipeOut") for pt in m.get(k, [])}
    for b, kind in runs:
        for p, q in segs(b):
            for m in solid:
                if (m["tag"], round(q[0], 2), round(q[1], 2)) in conn_pts or (m["tag"], round(p[0], 2), round(p[1], 2)) in conn_pts:
                    continue
                x0, x1, y0, y1, h = box(m)
                if min(p[2], q[2]) < h and max(p[0], q[0]) > x0 and min(p[0], q[0]) < x1 and max(p[1], q[1]) > y0 and min(p[1], q[1]) < y1:
                    fails.append(f"{kind} {b['id']} passes through {m['tag']}"); break
    joints = {(round(n["x"], 2), round(n["y"], 2), round(n["z"], 2)) for n in f["nodes"]}
    hs = [(b, (p, q)) for b in f["belts"] if not b.get("handRouted") for p, q in segs(b) if abs(p[2] - q[2]) < 1e-6]
    seen = set()
    for i, (a, (p, q)) in enumerate(hs):
        for b, (r, t) in hs[i + 1:]:
            if a["id"] == b["id"] or abs(p[2] - r[2]) > 0.9 or (a["id"], b["id"]) in seen:
                continue
            ax0, ax1, ay0, ay1 = min(p[0], q[0]), max(p[0], q[0]), min(p[1], q[1]), max(p[1], q[1])
            bx0, bx1, by0, by1 = min(r[0], t[0]), max(r[0], t[0]), min(r[1], t[1]), max(r[1], t[1])
            if ax0 <= bx1 + 1e-6 and bx0 <= ax1 + 1e-6 and ay0 <= by1 + 1e-6 and by0 <= ay1 + 1e-6:
                xc, yc = max(ax0, bx0), max(ay0, by0)
                ends = {(round(v[0], 2), round(v[1], 2)) for v in (p, q, r, t)}
                if (round(xc, 2), round(yc, 2)) in ends or (round(xc, 2), round(yc, 2), round(p[2], 2)) in joints:
                    continue
                seen.add((a["id"], b["id"]))
                fails.append(f"belts {a['id']} and {b['id']} cross at ({xc:.1f}, {yc:.1f}, z {p[2]:g})")
    # hand-routed terrain runs that cross: not a failure (the player lifts one over the other), but say where
    hr = [(b, s) for b in f["belts"] if b.get("handRouted") for s in segs(b)]
    for i, (a, (p, q)) in enumerate(hr):
        for b, (r, t) in hr[i + 1:]:
            if a["id"] == b["id"]:
                continue
            ax0, ax1, ay0, ay1 = min(p[0], q[0]), max(p[0], q[0]), min(p[1], q[1]), max(p[1], q[1])
            bx0, bx1, by0, by1 = min(r[0], t[0]), max(r[0], t[0]), min(r[1], t[1]), max(r[1], t[1])
            if (ax0 == ax1) == (bx0 == bx1):
                continue                      # parallel runs: overlaps are mergers on the lane, not crossings
            v, h = ((ax0, ay0, ay1), (by0, bx0, bx1)) if ax0 == ax1 else ((bx0, by0, by1), (ay0, ax0, ax1))
            if h[1] + 1e-6 < v[0] < h[2] - 1e-6 and v[1] + 1e-6 < h[0] < v[2] - 1e-6:
                warn.append(f"hand-routed {a['id']} crosses {b['id']} at ({v[0]:.0f}, {h[0]:.0f}): lift one over the other")
    # poles: Mk1 has 4 connections
    deg = defaultdict(int)
    for a, b in f["power"]["lines"]:
        deg[a] += 1; deg[b] += 1
    for p in f["power"]["poles"]:
        if deg[p["id"]] > 4:
            fails.append(f"pole {p['id']} has {deg[p['id']]} connections (Mk1: 4)")


def check(model, ctx, designer, plan=None):
    """G2 facility. Process blocks (kind 'block') add block.check (ports, pipe networks, loops, plan match, power).
    plan: the solver plan a block was built from (default: the steps copied into the layout)."""
    gd, tl = ctx.gd, ctx.tl
    fails, warn = [], []
    tiers = {t: r for t, r, _ in ctx.tiers}
    basis = {k: {t["tier"] for t in tl[k]} for k in ("lifts", "pipes", "pumps", "miners")}
    pump_cls = {t["class"] for t in tl["pumps"]}
    many = len(model["floors"]) > 1
    for s in model.get("facility", {}).get("storage", []):
        if (s["inRate"] or s["outRate"]) and s.get("bufferMin") is not None and s["bufferMin"] < 30:
            warn.append(f"storage {s['tag']} {s['item']}: only {s['bufferMin']:.0f} min of buffer")
    for f in model["floors"]:
        fails_all, warn_all = fails, warn
        fails, warn = [], []
        floor_checks(model, f, ctx, tiers, basis, pump_cls, fails, warn)
        fails_all += [f"{f['id']}: {x}" if many else x for x in fails]
        warn_all += [f"{f['id']}: {x}" if many else x for x in warn]
        fails, warn = fails_all, warn_all
    # designer limits
    bp_ok = designer is not None
    if not bp_ok:
        warn.append(f"no Blueprint Designer at tier {tl['tier']}: hand-build from the plans")
    for m in [m for f in model["floors"] for m in f["machines"]]:
        d = B.get(m["class"], {}).get("designer", {})
        if d.get("never") and not m.get("handPlaced"):
            fails.append(f"{m['tag']} ({m['machine']}) can never be in a blueprint but is not marked hand-placed")
        if bp_ok and not m.get("handPlaced") and RANK.get(d.get("min"), 0) > RANK[designer]:
            fails.append(f"designer: {m['machine']} needs the {d['min']} designer (have {designer})")
    for i in model["issues"]:
        if i.startswith("tier:") or "larger than" in i:
            (fails if bp_ok or i.startswith("tier:") else warn).append(i)
    unc = sorted({m["machine"] for f in model["floors"] for m in f["machines"] + model.get("facility", {}).get("site", {}).get("machines", []) if not m.get("calibrated")})
    if unc:
        warn.append("calibration: footprints/ports estimated for " + ", ".join(unc))
    if model["meta"]["facility"]["kind"] == "block":   # all on one slab: every machine reachable on foot (walked again here)
        L_, W_ = model["building"]["length"], model["building"]["width"]
        wk = LY.walk_check(dict(f, machines=[m for m in f["machines"] if not m.get("handPlaced") or m.get("onSlab")]), L_, W_, ground=True)
        if wk.get("unreachable"):
            fails.append(f"walk: unreachable {wk['unreachable']} (ground pipes, belts or junctions close them off)")
    elif not model["stats"]["walkable"]:
        warn.append("walk: unreachable " + "; ".join(f"{f['id']} {f['walk'].get('unreachable')}" for f in model["floors"] if f.get("walk", {}).get("unreachable")))
    if model["meta"]["facility"]["kind"] == "block":
        import block as BK
        bf, bw = BK.check(model, ctx, plan)
        fails += bf; warn += bw
    return {"G2 facility": {"pass": not fails, "failed": fails, "warnings": warn}}


def main(argv):
    gd = json.load(open(argv[1]))["gameData"]
    mp = json.load(open(argv[2])); outdir = argv[3]
    # the master plan's unlock basis (tier + MAM, or the save's purchases in <run>/unlocks.json)
    tl = techlevel.from_meta(gd, mp["meta"], os.path.dirname(os.path.abspath(argv[2])))
    designer = tl["designer"]
    only = opt(argv, "--site", None)
    buffer_min = float(opt(argv, "--buffer-min", "60"))
    summary = {}
    links = [l for l in mp["links"] if l["mode"] != "power"]   # power lines (grid power) are strung by hand between the sites
    for s in mp["sites"]:
        if only and s["id"] != only:
            continue
        if s["kind"] == "production":
            summary[s["id"]] = {"kind": "production", "note": f"run the plant pipeline on {s.get('plan')}"}
            continue
        if s["kind"] in ("source", "station", "yard"):   # planned elsewhere, in the save, or a standard yard (YD-1 modules): nothing to lay out here
            continue
        ctx = Ctx(gd, tl, mp["meta"].get("unlocks"))
        if s["kind"] == "storage" and s.get("module"):   # the standard hub module HM-1 (docs/18)
            import hub as HB
            mk_storage = lambda: HB.hub_module(s, links, ctx, designer, buffer_min)
        else:
            mk_storage = lambda: storage_hub(s, links, ctx, designer, buffer_min)
        model = {"power": lambda: power_plant(s, links, ctx, designer), "storage": mk_storage,
                 "outpost": lambda: outpost(s, links, ctx, designer)}[s["kind"]]()
        g = check(model, ctx, designer)
        d = os.path.join(outdir, s["id"]); os.makedirs(d, exist_ok=True)
        json.dump(model, open(os.path.join(d, "layout.json"), "w"), indent=1)
        json.dump(g, open(os.path.join(d, "gates.json"), "w"), indent=1)
        st = model["stats"]
        summary[s["id"]] = {"kind": s["kind"], "size": [st["building"]["lengthM"], st["building"]["widthM"], st["building"]["heightM"]],
                            "machines": st["elements"]["machines"], "tiles": st["tiles"]["count"], "G2": g["G2 facility"]["pass"],
                            "failed": g["G2 facility"]["failed"][:4], "warnings": len(g["G2 facility"]["warnings"])}
    os.makedirs(outdir, exist_ok=True)   # a plan may have only production sites (grid power, no hub, nothing mined)
    json.dump(summary, open(os.path.join(outdir, "facilities.json"), "w"), indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main(sys.argv)
