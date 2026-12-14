"""Hub module HM-1 (docs/18): the standard warehouse of a hub, one design in four sizes.

A building 40 m wide (one Mk2 designer tile) and 120 m (S) or 160 m long: a transfer floor L0 under one to three storage
floors, 12 m each. Everything comes in on one intake and is sorted into bays; payloads leave on one line.
- L0, the transfer floor: the intake line collects the collector belts (west wall), the unload platforms (rail side) and the
  unload truck stations (truck side) and lifts everything to L1. The payload line comes down from the storage floors and
  runs past the load docks; a router (Smart Splitter) at each load dock but the last sends the payload into that dock's lane.
- storage floors: a sort line runs round the floor (east along the south side, west along the north side) past the bays.
  Each container has a sorter on it (Smart Splitter: side output = the bay's item, straight on = overflow). What no bay
  takes goes up to the next floor, and on the top floor into the overflow bay (mixed). Each bay's two containers feed a
  gatherer with a gate (Smart Splitter, closed: every output None; FIN's Codeable Splitter replaces it, docs/18 WCS-1) onto
  the floor's payload line, which goes down floor by floor to L0. Belts run at the containers' upper ports (z 5): no lifts.
- site works, built by hand on the pad: the siding with its station (west, dead end) and platforms (rail side), the truck
  court with the truck stations and the roads (truck side), and the short belts and lifts from the docks to the wall.
Drawn with the rail on the north (local +y); as built (tile-bp's N-S mirror) the rail is on the south side.
Sizes: S 120 m, 1 storage floor, 8 bays; M 160 m, 1 floor, 12 bays; L 2 floors, 24 bays; XL 3 floors, 36 bays. "auto" takes
the smallest with a bay per item plus the overflow bay. The sorter filters are set in the game (the blueprint writes them
as None, so nothing is sorted until each bay's item is set: the bay signs say which).
"""
import math

import facility as FA
import layout as LY
import techlevel

W = 40.0
LEVEL = 12.0
Z_ST, Z_IN, Z_PAY0 = 5.0, 5.0, 8.0       # storage floor belts (containers' upper ports), L0 intake, L0 payload
SIZES = {"S": (120.0, 1), "M": (160.0, 1), "L": (160.0, 2), "XL": (160.0, 3)}
Y_SORT, Y_CONT, Y_GATH, Y_PAY = (2.5, 37.5), (8.5, 31.5), (15.5, 24.5), 20.0
Y_IN0, Y_RAIL, Y_TRUCK = 28.0, 60.0, -14.0   # L0 intake line; siding (drawn north); truck station centres (drawn south)
JX = 15.5                                    # a bay's drop to the payload line, from its west x
X_INTAKE = 4.0                               # intake riser L0 -> L1
X_PAY_W, X_PAY_L0 = 12.0, 16.0               # payload risers at the west end (between storage floors / to L0)
STAIR = (-8.0, 8.0, 8.0, 12.0)               # exterior stair tower on the west wall: x0, width, y0, depth
ROAD = (-16.0, 8.0, -49.0, -33.0)            # district road: x from -16 to L + 8, y (drawn south of the truck court)
ROAD_EXIT = (ROAD[0], (ROAD[2] + ROAD[3]) / 2)   # where the truck roads leave the pad: the district road's west end
FLIGHT = 4.0
POWER = {"Build_TrainStation_C": 50.0, "Build_TrainDockingStation_C": 50.0, "Build_TruckStation_C": 20.0}
SMART = "Build_ConveyorAttachmentSplitterSmart_C"
SINK, SINK_MW = "Build_ResourceSink_C", 30.0
X_OVF_OUT = 14.0                             # the top floor's sort line leaves through the rail-side wall here (past the overflow bay)
SINK_AT = (4.0, 48.0)                        # drawn: the AWESOME Sink on the rail apron, west of the siding's buffer stop, input to the wall


def rail_end(site, L):
    """Where the spur joins the siding (drawn frame) and which way it leaves: hubModule.railEntry "east" (the default: the
    station at the west, dead end) or "west" (the station at the east end; for a spur that arrives from the west side)."""
    if (site.get("module") or {}).get("railEntry", "east") == "west":
        return ROAD[0], -1.0, L - 24.0, -1.0           # entry x, outward dx, station x, the platforms' step direction
    return L - 8.0, 1.0, 24.0, 1.0


def expansion_drawn(L, cfg):
    """The plot reserved for a second module (drawn frame): the same module mirrored about the rail apron's outer edge, so
    the two sidings run 40 m apart and share one throat east of the pads; as built it lies on the rail (south) side."""
    y_e = Y_RAIL + 20.0
    along, across = cfg.get("expansionOffsetM", [0, 0])
    return (ROAD[0] + along, L + ROAD[1] + along, y_e + across, 2 * y_e - ROAD[2] + across)


def bays_x(L):
    """West x of the bays in one row: one bay in the first 40 m tile (after the west core), two in each middle tile, one
    in the last (before the sort line's east turn). A bay is 16 m: two containers 6 m apart, the gate, the drop to the
    payload line."""
    n = int(round(L / 40.0))
    return [20.0] + [x for i in range(1, n - 1) for x in (40.0 * i + 2.0, 40.0 * i + 20.0)] + [40.0 * (n - 1) + 2.0]


def x_ovf(k):
    return 8.0 + 3.0 * (k - 1)               # floor k's overflow riser (sort line up to floor k + 1)


def yaw_of(site):
    """The module's turn on the map (hubModule.yaw): 0, 90, 180 or 270 degrees, counter-clockwise seen from above (north
    up), about the site point. 0: the intake and the road exits west, the rail south, the trucks north (as built)."""
    return int(round(float((site.get("module") or {}).get("yaw", 0)) / 90.0)) % 4 * 90


def to_world(site, L, x, y, z=None):
    """World point (x east, y south) of a drawn local point (x east, y north, origin the SW corner as drawn) as built:
    the N-S mirror about the building's centre line, then the module's yaw about the site point."""
    a = math.radians(yaw_of(site)); c, s = round(math.cos(a)), round(math.sin(a))
    u, v = x - L / 2, W / 2 - y
    p = [site["x"] + u * c - v * s, site["y"] - (u * s + v * c)]
    return p + ([float(site["z"]) + z] if z is not None else [])


def dir_world(site, dx, dy):
    a = math.radians(yaw_of(site)); c, s = round(math.cos(a)), round(math.sin(a))
    return [float(dx * c + dy * s), float(dx * s - dy * c) * -1.0]


def box_world(site, L, x0, x1, y0, y1):
    pts = [to_world(site, L, x, y) for x in (x0, x1) for y in (y0, y1)]
    return {"x0": round(min(p[0] for p in pts), 1), "x1": round(max(p[0] for p in pts), 1),
            "y0": round(min(p[1] for p in pts), 1), "y1": round(max(p[1] for p in pts), 1)}


def geometry(site):
    """World points of a module as built, for the master plan before the layout: the pad box, the road exit, the collector
    belts' entry at the west wall and the rail entry at the siding's east end, each with its outward direction."""
    size = pick_size(len(site.get("items", {})), (site.get("module") or {}).get("size", "auto"))
    L = SIZES[size][0]
    return {"size": size, "lengthM": L, "yaw": yaw_of(site),
            "pad": box_world(site, L, min(ROAD[0], STAIR[0]), L + ROAD[1], ROAD[2], Y_RAIL + 20.0),
            "roadExit": to_world(site, L, ROAD_EXIT[0], ROAD_EXIT[1], 0.0), "roadDir": dir_world(site, -1.0, 0.0),
            "beltIn": to_world(site, L, 0.0, 34.0, 0.0), "beltDir": dir_world(site, -1.0, 0.0),
            "railEntry": to_world(site, L, rail_end(site, L)[0], Y_RAIL, 0.0), "railDir": dir_world(site, rail_end(site, L)[1], 0.0),
            "expansion": box_world(site, L, *expansion_drawn(L, site.get("module") or {})) if (site.get("module") or {}).get("expansion", "rail") == "rail" else None}


def pick_size(n_items, want="auto"):
    if want in SIZES:
        return want
    for s in ("S", "M", "L", "XL"):
        L, n = SIZES[s]
        if 2 * len(bays_x(L)) * n >= n_items + 1:
            return s
    return "XL"


def floor(fid, k, name, L):
    f = FA.new_floor(name, L, W, LEVEL, 0.0)
    f.update({"id": fid, "index": k, "ffl": LEVEL * k, "zBus": Z_ST if k else Z_IN, "depth": W})
    return f


def node(f, kind, x, y, z, lane, **kw):
    f["nodes"].append({"kind": kind, "x": round(x, 3), "y": round(y, 3), "z": z, "lane": lane, **kw})


def hub_module(site, links, ctx, designer, buffer_min=60.0):
    gd, tl = ctx.gd, ctx.tl
    cfg = site.get("module") or {}
    allg = {**gd.get("resources", {}), **gd["items"]}
    by_name = {v["displayName"]: k for k, v in allg.items()}
    stack = lambda nm: (allg.get(by_name.get(nm), {}) or {}).get("stackSize") or 100
    cont = "Build_StorageContainerMk2_C" if "Build_StorageContainerMk2_C" in tl["buildings"] else "Build_StorageContainerMk1_C"
    cb = FA.B[cont]
    if cont != "Build_StorageContainerMk2_C":
        ctx.issues.append("hub module: designed for the Industrial Storage Container (upper ports at z 5); the basis has only the Mk1 container")
    if "Build_FoundationPassthrough_Lift_C" not in tl["buildings"]:
        ctx.issues.append("tier: the hub module's lifts pass the floors through Conveyor Lift Floor Holes, not in the basis "
                          "(AWESOME Shop, 1 coupon): add \"Conveyor Lift Floor Hole\" to plannedUnlocks")
    if SMART not in tl["buildings"]:
        ctx.issues.append("hub module: sorting needs the Smart Splitter (MAM Caterium); without it the bays cannot be filled from one intake")
    maxr = ctx.max_rate()
    S = FA.DES.get(designer or "Mk2", 40.0)
    items = site.get("items", {})
    flow = lambda v: max(v.get("in", 0.0), v.get("out", 0.0) + v.get("deliver", 0.0))
    names = sorted(items, key=lambda k: (-flow(items[k]), k))
    size = pick_size(len(names), cfg.get("size", "auto"))
    L, nst = SIZES[size]
    xs = bays_x(L)
    slots = [(k, row, bx) for k in range(1, nst + 1) for row, seq in (("A", xs), ("B", xs[::-1])) for bx in seq]   # sort-line order
    if len(names) + 1 > len(slots):
        ctx.issues.append(f"hub module {size}: {len(names)} items and the overflow bay need {len(names) + 1} bays, it has {len(slots)}; "
                          f"the last items share the overflow bay")
    ov = slots[-1]                              # the overflow bay: last on the top floor's sort line
    bays = []
    for i, (k, row, bx) in enumerate(slots):
        it = names[i] if i < len(names) and (k, row, bx) != ov else None
        bays.append({"floor": k, "row": row, "bx": bx, "item": it, "overflow": (k, row, bx) == ov,
                     "tag": f"ST-{k}{row}{(xs.index(bx) + 1):02d}"})
    rin_all = sum(v.get("in", 0.0) for v in items.values())
    rout_all = sum(v.get("out", 0.0) + v.get("deliver", 0.0) for v in items.values())
    # the intake and the sort lines are sized for the top unlocked belt (hubModule.intakeTier "top", the default): more items
    # and more plants join the same belt later without rebuilding the module; "need" sizes them for today's rate
    rin_size = maxr if cfg.get("intakeTier", "top") == "top" else rin_all
    t_in = ctx.tier(rin_size)
    # overflow: the overflow bay's two containers take what no bay takes, and when they are full the top floor's sort line
    # runs on to an AWESOME Sink on the rail apron (on a Power Switch): the single intake never stops. Without a sink the
    # line ends in the overflow bay, and when that fills the intake backs up to the plants' docks.
    sink_on = cfg.get("sink", True) is not False and SINK in tl["buildings"]
    if cfg.get("sink", True) is not False and not sink_on:
        ctx.issues.append("hub module: no AWESOME Sink in the basis: the overflow bay is the sort line's end, and when it is full the intake stops")
    if rin_all > maxr + 1e-6:
        ctx.issues.append(f"hub module: the single intake carries {rin_all:g}/min, more than one {ctx.tiers[-1][0]} belt ({maxr:g}); add a second intake (docs/18: at 80 %)")
    sign = techlevel.signs_ok(tl)
    floors = [floor("L0", 0, "Transfer floor: intake, payload, docks", L)]
    storage = []

    # ------------------------------------------------ storage floors
    for k in range(1, nst + 1):
        f = floor(f"L{k}", k, f"Storage floor {k}", L)
        floors.append(f)
        top = k == nst
        z = Z_ST
        mine = [b for b in bays if b["floor"] == k]
        # sort line: from the intake riser (L1) or the overflow riser of the floor below, round the floor
        start = [[X_INTAKE, Y_SORT[0], z]] if k == 1 else [[x_ovf(k - 1), Y_SORT[1], z], [2.0, Y_SORT[1], z], [2.0, Y_SORT[0], z]]
        path = start + [[L - 4.0, Y_SORT[0], z], [L - 4.0, Y_SORT[1], z]]
        ob = next((b for b in mine if b["overflow"]), None)
        if ob and sink_on:     # past the overflow bay, out through the rail-side wall to the sink (site works: the lift down)
            path += [[X_OVF_OUT, Y_SORT[1], z], [X_OVF_OUT, W - 0.5, z]]
        elif ob:
            path += [[ob["bx"] + 3.5, Y_SORT[1], z], [ob["bx"] + 3.5, Y_CONT[1] + 4.0, z]]
        else:
            path += [[x_ovf(k), Y_SORT[1], z]]
            f["risers"].append({"stream": f"SORT{k}", "item": None, "x": x_ovf(k), "y": Y_SORT[1], "z0": z, "z1": LEVEL + Z_ST, "dir": "up",
                                "rate": round(rin_all, 3), "tier": t_in, "to": f"L{k + 1}"})
        sid = f"L{k}-SORT"
        FA.belt(f, sid, "sort", None, rin_all, path, ctx, mixed=True, tier=t_in)
        if ob and sink_on:     # through the wall: placed by hand with the lift down to the sink (site works)
            FA.belt(f, "OVF-OUT", "handoff", None, rin_all, [[X_OVF_OUT, W - 0.5, z], [X_OVF_OUT, W + 1.0, z]], ctx, mixed=True, handRouted=True, tier=t_in)
        if k > 1:
            f["openings"].append({"slab": True, "x": x_ovf(k - 1), "y": Y_SORT[1], "stream": f"SORT{k - 1}", "kind": "lift-passthrough", "dir": "up"})
        else:
            f["openings"].append({"slab": True, "x": X_INTAKE, "y": Y_SORT[0], "stream": "INTAKE", "kind": "lift-passthrough", "dir": "up"})
        # payload line: floor 1 flows west (to L0 at the west end), the floors above alternate
        west = k % 2 == 1
        jx = sorted({b["bx"] + JX for b in mine})
        x_end = (X_PAY_L0 if k == 1 else X_PAY_W) if west else L - 12.0
        if k < nst:
            x_start = X_PAY_W if west is False else L - 12.0      # the arrival from floor k + 1 (it ends where this one starts)
        else:
            x_start = jx[-1] if west else jx[0]
        pid = f"L{k}-PAY"
        rpay = maxr                                   # kits leave at the top belt speed
        FA.belt(f, pid, "payload", None, rpay, [[x_start, Y_PAY, z], [x_end, Y_PAY, z]], ctx, mixed=True)
        f["openings"].append({"slab": True, "x": x_end, "y": Y_PAY, "stream": f"PAY{k}", "kind": "lift-passthrough", "dir": "down"})
        below = floors[k - 1]
        below["risers"].append({"stream": f"PAY{k}", "item": None, "x": x_end, "y": Y_PAY, "z0": Z_PAY0 if k == 1 else Z_ST, "z1": LEVEL + Z_ST,
                                "dir": "down", "rate": round(rpay, 3), "tier": ctx.tier(rpay), "to": f"L{k - 1}"})
        for x in jx:
            node(f, "merger", x, Y_PAY, z, pid)
        # bays
        for b in mine:
            it, bx, row = b["item"], b["bx"], b["row"]
            ri = 0 if row == "A" else 1
            yc, ys, yg = Y_CONT[ri], Y_SORT[ri], Y_GATH[ri]
            s_ = 1 if row == "A" else -1                      # +y towards the aisle
            v = items.get(it, {}) if it else {}
            rin, rout = v.get("in", 0.0), v.get("out", 0.0) + v.get("deliver", 0.0)
            cs = []
            for j, cx in enumerate((bx + 3.5, bx + 9.5)):
                m = FA.mk(f"{b['tag']}{chr(65 + j)}", cont, cx, yc, 0 if row == "A" else 180, item=it or ("mixed" if b["overflow"] else None))
                f["machines"].append(m); cs.append(m)
                pin = m["in"][1] if len(m["in"]) > 1 else m["in"][0]
                if not (b["overflow"] and j == 0 and not sink_on):   # without a sink the overflow bay's west container is the line's end
                    bid = f"{b['tag']}{chr(65 + j)}-IN"
                    FA.belt(f, bid, "sorted", it, rin / 2.0, [[cx, ys, z], [cx, pin["face"][1], z]], ctx)
                    # sorters: the bay's item to the side, the rest straight on; the overflow bay: anything to the side, straight
                    # on (to the sink) only when its containers are full
                    node(f, "splitter", cx, ys, z, sid, machine=m["tag"],
                         **({"smart": ["overflow", "any", "any"], "role": "overflow"} if b["overflow"] and sink_on else {} if b["overflow"]
                            else {"smart": ["overflow", "none", "none"], "filter": it, "role": "sorter"}))
            # gatherer: west container's output turns east, the east container merges, the gate, the drop to the payload line
            po = [c["out"][1] if len(c["out"]) > 1 else c["out"][0] for c in cs]
            gid = f"{b['tag']}-OUT"
            FA.belt(f, gid, "gather", it, maxr, [[cs[0]["x"], po[0]["face"][1], z], [cs[0]["x"], yg, z], [bx + JX, yg, z], [bx + JX, Y_PAY, z]], ctx)
            FA.belt(f, f"{gid}-{cs[1]['tag']}", "connector", it, maxr, [[cs[1]["x"], po[1]["face"][1], z], [cs[1]["x"], yg, z]], ctx)
            node(f, "merger", cs[1]["x"], yg, z, gid, machine=cs[1]["tag"])
            node(f, "splitter", bx + 12.5, yg, z, gid, smart=["none", "none", "none"], role="gate", gate=b["tag"], wcs=True)
            cap = 2 * cb["slots"] * (stack(it) if it else 100)
            storage.append({"tag": b["tag"], "item": it or ("mixed overflow" if b["overflow"] else "spare"), "floor": f["id"], "row": row, "x": bx,
                            "containers": 2, "class": cont, "slots": 2 * cb["slots"], "stack": stack(it) if it else None,
                            "capacityItems": cap if it else None, "inRate": round(rin, 3), "outRate": round(rout, 3), "deliverRate": round(v.get("deliver", 0.0), 3),
                            "bufferMin": round(cap / max(rin, rout), 1) if it and max(rin, rout) > 0 else None,
                            "inDocks": [], "outDocks": [], "spare": not it and not b["overflow"], "overflow": b["overflow"]})
            f["zones"].append({"kind": "storage", "label": f"{b['tag']} {it or ('OVERFLOW (mixed)' if b['overflow'] else 'SPARE')}",
                               "x0": bx, "x1": bx + JX + 0.5, "y0": yc - 6.0, "y1": yc + 6.0, "row": row})
            if sign:
                f["signs"].append({"x": bx + 3.5, "y": round(yc + s_ * 5.6, 3), "z": 7.0, "yaw": 180 if row == "A" else 0, "text": b["tag"],
                                   "label": (it or ("OVERFLOW" if b["overflow"] else "SPARE")).upper()})
        f["zones"].append({"kind": "aisle", "label": "AISLE (payload line overhead)", "x0": 0.0, "x1": L, "y0": Y_GATH[0] + 1.0, "y1": Y_GATH[1] - 1.0})

    # ------------------------------------------------ L0: docks, intake, payload
    f0 = floors[0]
    site_works = {"note": "built by hand on the pad, not in the blueprints: the siding, station and platforms, truck stations, "
                          "the belts and lifts between the docks and the wall, the aprons and roads. Truck fuel (the stations' fuel input) by hand: "
                          "a container of coal or packaged fuel beside each station",
                  "machines": [], "belts": [], "lifts": [], "rails": [], "areas": [], "reserved": []}
    ports = []
    hub_links = [l for l in links if "HUB" in (l["from"], l["to"]) and l["mode"] != "power"]
    lrate = lambda lk: round(sum(i["rate"] for i in next((l for l in hub_links if l["id"] == lk), {}).get("items", [])), 3)
    tr_in = [l for l in hub_links if l["mode"] == "train" and l["to"] == "HUB"]
    tr_out = [l for l in hub_links if l["mode"] == "train" and l["from"] == "HUB"]
    tk_in = [l for l in hub_links if l["mode"] == "truck" and l["to"] == "HUB"]
    tk_out = [l for l in hub_links if l["mode"] == "truck" and l["from"] == "HUB"]
    belts_in = [l for l in hub_links if l["mode"] == "belt" and l["to"] == "HUB"]
    for l in hub_links:
        if l["mode"] == "belt" and l["from"] == "HUB":
            ctx.issues.append(f"hub module: belt dispatch {l['id']} from the hub is not laid out (v1: payloads leave by train or truck)")
    rail = bool(tr_in or tr_out or any(l["mode"] == "rail" for l in hub_links) or cfg.get("rail", True))
    # rail side (drawn north): the station at the west (dead) end, platforms FP1..FP4 east of it, the rear locomotive's
    # place, the entry at the east end. Day one builds one platform per train link direction (at least one in, one out).
    fp_role = (["unload"] * max(1, len(tr_in)) + ["load"] * max(1, len(tr_out)))[:4] if rail else []
    entry_x, out_dx, st_x, step = rail_end(site, L)
    if rail:
        stn = FA.mk("TRS-HM", "Build_TrainStation_C", st_x, Y_RAIL, 180, handPlaced=True, reason="site works: train station (hub siding)", powerMW=POWER["Build_TrainStation_C"])
        site_works["machines"].append(stn)
    fps = []
    for i in range(4):
        xc = st_x + step * 16.0 * (i + 1)
        if i < len(fp_role):
            role = fp_role[i]
            ls = (tr_in if role == "unload" else tr_out)
            lk = ls[min(i if role == "unload" else i - fp_role.index("load"), len(ls) - 1)]["id"] if ls else None
            m = FA.mk(f"FP-{i + 1}", "Build_TrainDockingStation_C", xc, Y_RAIL, 180, handPlaced=True, reason=f"site works: freight platform ({role})",
                      dock={"mode": "train", "load": role == "load", "link": lk}, powerMW=POWER["Build_TrainDockingStation_C"])
            site_works["machines"].append(m); fps.append((m, role, lk))
        elif rail:
            site_works["reserved"].append({"kind": "platform", "label": f"FP-{i + 1} reserved", "x0": xc - 8, "x1": xc + 8, "y0": Y_RAIL - 17, "y1": Y_RAIL + 17})
    if rail:
        site_works["rails"].append({"id": "RS-HM", "kind": "siding", "points": [[st_x - step * 12.0, Y_RAIL, 0.0], [entry_x, Y_RAIL, 0.0]],
                                    "note": f"buffer stop at the {'west' if step > 0 else 'east'} end; station + 4 platforms + the rear locomotive "
                                            f"(bi-directional trains), entry from the {'east' if out_dx > 0 else 'west'}"})
        site_works["areas"].append({"kind": "apron", "label": "rail apron (foundations)", "x0": min(0.0, entry_x), "x1": L, "y0": W, "y1": Y_RAIL + 20.0})
    # truck side (drawn south): truck court with up to 4 stations, one-way service road, district road
    ts_role = (["load"] * len(tk_out) + ["unload"] * len(tk_in))[:4]   # a truck station per truck link; the rest reserved
    tss = []
    for i in range(4):
        xc = 40.0 + 24.0 * i
        if i < len(ts_role):
            role = ts_role[i]
            ls = (tk_in if role == "unload" else tk_out)
            j = i if role == "load" else i - ts_role.index("unload")
            lk = ls[min(j, len(ls) - 1)]["id"] if ls else None
            m = FA.mk(f"TS-{i + 1}", "Build_TruckStation_C", xc, Y_TRUCK, 180, handPlaced=True, reason=f"site works: truck station ({role})",
                      dock={"mode": "truck", "load": role == "load", "link": lk}, powerMW=POWER["Build_TruckStation_C"])
            site_works["machines"].append(m); tss.append((m, role, lk))
        else:
            site_works["reserved"].append({"kind": "truck station", "label": f"TS-{i + 1} reserved", "x0": xc - 8, "x1": xc + 8, "y0": Y_TRUCK - 11, "y1": Y_TRUCK + 11})
    site_works["areas"] += [{"kind": "court", "label": "truck court", "x0": 24.0, "x1": 136.0, "y0": -25.0, "y1": 0.0},
                            {"kind": "road", "label": "service road (one way, west to east)", "x0": 0.0, "x1": L, "y0": -33.0, "y1": -25.0},
                            {"kind": "road", "label": "district road", "x0": ROAD[0], "x1": L + ROAD[1], "y0": ROAD[2], "y1": ROAD[3]}]
    # the overflow's end: the AWESOME Sink on the rail apron (west of the buffer stop), fed by a lift down outside the wall
    if sink_on:
        z_top = LEVEL * nst + Z_ST
        sk = FA.mk("SINK-1", SINK, SINK_AT[0], SINK_AT[1], 0, handPlaced=True, powerMW=SINK_MW, switched=True,
                   reason="site works: AWESOME Sink at the overflow's end, on a Power Switch (open it to keep the overflow instead)")
        site_works["machines"].append(sk)
        sp = sk["in"][0]
        site_works["lifts"].append({"kind": "drop", "x": X_OVF_OUT, "y": W + 1.0, "z0": z_top, "z1": sp["z"], "dir": "down", "machine": "SINK-1"})
        site_works["belts"].append({"id": "OVF-SINK", "points": [[X_OVF_OUT, W + 1.0, sp["z"]], [sp["face"][0], W + 1.0, sp["z"]], [sp["face"][0], sp["face"][1], sp["z"]]], "item": None})
        site_works["switches"] = [{"tag": "PSW-SINK", "class": "Build_PowerSwitch_C", "x": SINK_AT[0] - 10.0, "y": SINK_AT[1], "feeds": "SINK-1",
                                   "note": "closed: the overflow is sunk (coupons); open: the overflow bay fills and then the intake backs up to the plants' docks"}]
        if min(a_["x0"] for a_ in site_works["areas"] if a_["kind"] == "apron") > SINK_AT[0] - 8.0:   # the part of the sink west of the apron
            site_works["areas"].append({"kind": "apron", "label": "sink pad (foundations)", "x0": SINK_AT[0] - 8.0, "x1": 0.0, "y0": W, "y1": SINK_AT[1] + 8.0})
    # a second module (the expansion): the plot reserved on the rail side, the same module mirrored, its own items
    exp = expansion_drawn(L, cfg) if cfg.get("expansion", "rail") == "rail" else None
    if exp:
        site_works["reserved"].append({"kind": "module", "label": "HM-1 #2 reserved · future siding and storage",
                                       "z": cfg.get("expansionFloorM", site["z"]) - site["z"],
                                       "x0": exp[0], "x1": exp[1], "y0": exp[2], "y1": exp[3]})
    # feeders onto the intake line (y 28, flowing west): collector belts at the west wall, unload docks through the walls
    feeders = []     # (x on the line, belt points up to the line, link, kind)
    for c, l in enumerate([l for l in belts_in for _ in range(max(1, sum(b_.get("count", 1) for b_ in l.get("belts", [])) or 1))][:3]):
        yc_, xm = 32.0 + 2.0 * c, 8.0 + 4.0 * c
        feeders.append((xm, [[0.5, yc_, Z_IN], [xm, yc_, Z_IN], [xm, Y_IN0, Z_IN]], l["id"], "collector"))
        ports.append({"id": f"P-IN-{l['id']}-{c + 1}", "dir": "in", "item": None if len(l["items"]) > 1 else l["items"][0]["item"],
                      "rate": round(sum(i["rate"] for i in l["items"]), 3), "mode": "belt", "x": 0.5, "y": yc_, "z": Z_IN, "link": l["id"], "via": "collector belt"})
    if len(belts_in) > 3:
        ctx.issues.append(f"hub module: {len(belts_in)} collector belts; the west wall takes 3 (merge the rest before the hub)")
    for m, role, lk in fps:
        if role != "unload":
            continue
        o = m["out"][1]
        x = o["face"][0]
        site_works["belts"].append({"id": f"{m['tag']}-OUT", "points": [[x, o["face"][1], Z_IN], [x, W - 0.5, Z_IN]], "item": None})
        feeders.append((x, [[x, W - 0.5, Z_IN], [x, Y_IN0, Z_IN]], lk, "platform"))
    for m, role, lk in tss:
        if role != "unload":
            continue
        o = m["out"][1]
        x = o["face"][0]
        site_works["belts"].append({"id": f"{m['tag']}-OUT", "points": [[x, o["face"][1], Z_IN], [x, 0.5, Z_IN]], "item": None})
        feeders.append((x, [[x, 0.5, Z_IN], [x, Y_IN0, Z_IN]], lk, "truck"))
    feeders.sort(key=lambda t: -t[0])
    lead = feeders[0]
    FA.belt(f0, "L0-INTAKE", "intake", None, rin_all, lead[1] + [[X_INTAKE, Y_IN0, Z_IN], [X_INTAKE, Y_SORT[0], Z_IN]], ctx, mixed=True, link=lead[2], tier=t_in)
    f0["risers"].append({"stream": "INTAKE", "item": None, "x": X_INTAKE, "y": Y_SORT[0], "z0": Z_IN, "z1": LEVEL + Z_ST, "dir": "up",
                         "rate": round(rin_all, 3), "tier": t_in, "to": "L1"})
    for x, pts, lk, kind in feeders[1:]:
        FA.belt(f0, f"L0-IN-{kind[:2].upper()}{int(x)}", "intake", None, rin_all, pts, ctx, mixed=True, link=lk, tier=t_in)
        node(f0, "merger", x, Y_IN0, Z_IN, "L0-INTAKE")
    for m, role, lk in fps + tss:
        if role == "unload":
            ports.append({"id": f"P-IN-{m['tag']}", "dir": "in", "item": None, "rate": lrate(lk), "mode": m["dock"]["mode"], "x": m["out"][1]["face"][0],
                          "y": W - 0.5 if m["dock"]["mode"] == "train" else 0.5, "z": Z_IN, "link": lk, "dock": m["tag"]})
    # payload line on L0 (z 8, flowing east from the riser): a router at each load dock lane, the last lane is the line's end
    lanes = []
    for m, role, lk in fps + tss:
        if role != "load":
            continue
        p = m["in"][1] if m["dock"]["mode"] == "train" else next(q for k_, q in enumerate(m["in"]) if k_ != (FA.B["Build_TruckStation_C"].get("fuelInput") or 0) and q["z"] > 2)
        x, north = p["face"][0], m["dock"]["mode"] == "train"
        yw = W - 0.5 if north else 0.5
        lanes.append((x, yw, m, lk))
        lift_y = p["y"]
        site_works["belts"].append({"id": f"{m['tag']}-IN", "points": [[x, yw, Z_PAY0], [x, lift_y, Z_PAY0]], "item": None})
        site_works["lifts"].append({"kind": "drop", "x": x, "y": lift_y, "z0": p["z"], "z1": Z_PAY0, "dir": "down", "machine": m["tag"]})
        site_works["belts"].append({"id": f"{m['tag']}-IN2", "points": [[x, lift_y, p["z"]], [x, p["face"][1], p["z"]]], "item": None})
        ports.append({"id": f"P-OUT-{m['tag']}", "dir": "out", "item": None, "rate": lrate(lk), "mode": m["dock"]["mode"], "x": x, "y": yw, "z": Z_PAY0, "link": lk, "dock": m["tag"]})
    lanes.sort(key=lambda t: t[0])
    if lanes:
        last = lanes[-1]
        FA.belt(f0, "L0-PAY", "dispatch", None, maxr, [[X_PAY_L0, Y_PAY, Z_PAY0], [last[0], Y_PAY, Z_PAY0], [last[0], last[1], Z_PAY0]], ctx, mixed=True, link=last[3])
        for x, yw, m, lk in lanes[:-1]:
            node(f0, "splitter", x, Y_PAY, Z_PAY0, "L0-PAY", smart=["any", "none", "none"], role="router", dock=m["tag"], wcs=True)
            FA.belt(f0, f"L0-LANE-{m['tag']}", "dispatch", None, maxr, [[x, Y_PAY, Z_PAY0], [x, yw, Z_PAY0]], ctx, mixed=True, link=lk)
    else:
        ctx.issues.append("hub module: no load dock (no train or truck link out of the hub): the payload line ends at L0")
        FA.belt(f0, "L0-PAY", "payload", None, 1.0, [[X_PAY_L0, Y_PAY, Z_PAY0], [X_PAY_L0 + 8.0, Y_PAY, Z_PAY0]], ctx, mixed=True)
    f0["openings"] = []
    for l in hub_links:
        if l["mode"] in ("train", "rail"):
            ports.append({"id": f"P-RAIL-{l['id']}", "dir": "in" if l["to"] == "HUB" else "out", "item": None, "rate": lrate(l["id"]), "mode": l["mode"],
                          "x": entry_x, "y": Y_RAIL, "z": 0.0, "link": l["id"], "via": "siding entry"})
        elif l["mode"] == "truck":
            ports.append({"id": f"P-ROAD-{l['id']}", "dir": "in" if l["to"] == "HUB" else "out", "item": None, "rate": lrate(l["id"]), "mode": "truck",
                          "x": ROAD_EXIT[0], "y": ROAD_EXIT[1], "z": 0.0, "link": l["id"], "via": "district road"})
    f0["zones"] += [{"kind": "core", "label": "CONTROL ROOM (WCS-1 computer and board)", "x0": 0.0, "x1": 14.0, "y0": 4.0, "y1": 16.0},
                    {"kind": "transfer", "label": "TRANSFER: intake line (z 5), payload line and dock lanes (z 8)", "x0": 14.0, "x1": L, "y0": 0.0, "y1": W}]
    pw = round(sum(m.get("powerMW") or 0.0 for m in site_works["machines"]), 1)
    f0["powerMW"] = pw

    # ------------------------------------------------ stair, shell, frame, lights
    x0s, ws, y0s, ds = STAIR
    H = LEVEL * (nst + 1)
    flights, landings = [], []
    for j in range(int(H // FLIGHT)):
        zf, lane_a = j * FLIGHT, j % 2 == 0
        xl = x0s if lane_a else x0s + ws / 2
        yf, yt = (y0s + 4, y0s + 8) if lane_a else (y0s + 8, y0s + 4)
        owner = max(i for i, fl in enumerate(floors) if fl["ffl"] <= zf + 1e-6)
        flights.append({"x0": xl, "x1": xl + ws / 2, "yFrom": yf, "yTo": yt, "z0": zf, "z1": zf + FLIGHT, "floor": floors[owner]["id"]})
    for j in range(int(H // FLIGHT) + 1):
        zl, north = j * FLIGHT, j % 2 == 1
        yl = y0s + 8 if north else y0s
        landings.append({"x0": x0s, "x1": x0s + ws, "y0": yl, "y1": yl + 4, "z": zl, "floorLanding": abs(zl % LEVEL) < 1e-6})
    stair = {"x0": x0s, "x1": x0s + ws, "y0": y0s, "y1": y0s + ds, "flightRise": FLIGHT, "flights": flights, "landings": landings,
             "note": "exterior stair tower on the west wall: catwalk stairs, 4 m rise per 4 m run; a door on every floor"}
    for f in floors:
        north = int(round(f["ffl"] / FLIGHT)) % 2 == 1
        door_y = y0s + (ds - 2 if north else 2)
        f["door"] = {"x": 0.0, "y": door_y, "landing": "north" if north else "south"}
        f["walls"] = LY.shell_walls(f, L, W, S, doors=(("W", door_y),))
        f["columns"] = [{"x": i * LY.BAY, "y": y} for i in range(int(L // LY.BAY) + 1) for y in (0.0, W)] + \
                       [{"x": x, "y": j * LY.BAY} for j in range(1, int(W // LY.BAY)) for x in (0.0, L)]
        # A pillar foot projects into the two stair lanes and the open gate.
        f["columns"] = [c for c in f["columns"] if not (c["x"] == 0 and y0s <= c["y"] <= y0s + ds)]
        f["frame"] = LY.frame_beams(f, L, W, S, pilasters=False)
        f["lights"] = LY.light_grid(f, L, W, S)
        f["slab"]["tiles"] = [[i * LY.BAY + LY.BAY / 2, j * LY.BAY + LY.BAY / 2] for i in range(int(L // LY.BAY)) for j in range(int(W // LY.BAY))]
        f["signs"] = f["signs"] if sign else []

    # ------------------------------------------------ tiles, stats, the facility record
    issues = ctx.issues
    tiles, couplings = LY.make_tiles(floors, stair, L, W, S, designer or "Mk2", issues, roof=True)
    for f in floors:
        f["walk"] = LY.walk_check(f, L, W)
    hand = [{"tag": m["tag"], "class": m["class"], "reason": m["reason"]} for m in site_works["machines"]]
    # what the site works cost beyond the docks (project.mjs adds it to the hub's bill): the aprons, court and roads in 1 m
    # foundations, the siding's track (one unit per 12 m, as the master plan costs track), the outside belts and lifts
    slab = techlevel.slab_class(tl)
    cost = []
    if slab:
        nf = sum(math.ceil((a["x1"] - a["x0"]) / 8.0) * math.ceil((a["y1"] - a["y0"]) / 8.0) for a in site_works["areas"])
        cost.append({"class": slab, "n": nf, "what": "foundations under the rail apron, truck court, service and district roads"})
    for r in site_works["rails"]:
        Lr = sum(math.dist(p_[:2], q_[:2]) for p_, q_ in zip(r["points"], r["points"][1:]))
        cost.append({"class": "Build_RailroadTrack_C", "n": math.ceil(Lr / 12.0), "what": f"{r['id']} siding, {Lr:.0f} m of track"})
    if site_works["belts"]:
        bcls = ctx.tiers[min(len(ctx.tiers) - 1, next((i for i, (_, r_, _) in enumerate(ctx.tiers) if rin_size <= r_ + 1e-6), len(ctx.tiers) - 1))][2]
        Lb = sum(math.dist(p_[:2], q_[:2]) for b in site_works["belts"] for p_, q_ in zip(b["points"], b["points"][1:]))
        cost.append({"class": bcls, "n": math.ceil(Lb / 2.0), "what": f"{Lb:.0f} m of belt from the docks to the walls"})
    if site_works["lifts"]:
        lcls = next((c for c in ("Build_ConveyorLiftMk3_C", "Build_ConveyorLiftMk2_C", "Build_ConveyorLiftMk1_C") if c in tl["buildings"]), None)
        if lcls:
            cost.append({"class": lcls, "n": len(site_works["lifts"]), "what": "lifts at the docks" + (" and down to the sink" if sink_on else "")})
    if sink_on:
        cost.append({"class": SINK, "n": 1, "what": "AWESOME Sink at the overflow's end"})
        if "Build_PowerSwitch_C" in tl["buildings"]:
            cost.append({"class": "Build_PowerSwitch_C", "n": 1, "what": "Power Switch on the sink's line"})
    site_works["cost"] = cost
    swap = [{"tag": f"{n.get('gate') or n.get('dock')}", "floor": f["id"], "role": n["role"], "class": SMART,
             "note": "in the blueprint as a closed Smart Splitter; with FicsIt-Networks, swap it for a Codeable Splitter in the same place (docs/18 WCS-1)"}
            for f in floors for n in f["nodes"] if n.get("wcs")]
    # pad (world, as built: the N-S mirror about the building's centre line, rail on the south side) for the site gate
    yaw = yaw_of(site); a_ = math.radians(yaw); c_, s_ = round(math.cos(a_)), round(math.sin(a_))
    ox, oy = site["x"] - L / 2 * c_ + W / 2 * s_, site["y"] + L / 2 * s_ + W / 2 * c_   # local (0, 0) as drawn, before the mirror (the viewer's frame)
    ext = [a for a in site_works["areas"]] + [{"x0": x0s, "x1": L, "y0": 0.0, "y1": W}]
    dx0, dx1 = min(a["x0"] for a in ext), max(a["x1"] for a in ext)
    dy0, dy1 = min(a["y0"] for a in ext), max(a["y1"] for a in ext)
    pad = dict(box_world(site, L, dx0, dx1, dy0, dy1), note="world box of the pad as built (building, aprons, truck court, roads); y south")
    term = {"standard": "HM-1 L0", "links": sorted({l["id"] for l in hub_links if l["mode"] in ("train", "truck", "belt")}),
            "sorters": sum(1 for f in floors for n in f["nodes"] if n.get("role") == "sorter"),
            "gates": sum(1 for f in floors for n in f["nodes"] if n.get("role") == "gate"),
            "routers": sum(1 for f in floors for n in f["nodes"] if n.get("role") == "router"),
            "note": "Smart Splitters: sorters (set each side output to its bay's item, straight on = overflow), gates and routers (closed; FIN Codeable Splitters later)"}
    module = {"standard": "HM-1", "size": size, "lengthM": L, "widthM": W, "heightM": H, "storageFloors": nst, "bays": len(bays),
              "itemBays": sum(1 for b in bays if b["item"]), "spareBays": sum(1 for b in bays if not b["item"] and not b["overflow"]),
              "overflowBay": next(b["tag"] for b in bays if b["overflow"]), "platforms": {"built": len(fps), "reserved": 4 - len(fps) if rail else 0},
              "truckStations": {"built": len(tss), "reserved": 4 - len(tss)}, "intakeRate": round(rin_all, 2), "payloadRate": round(rout_all, 2),
              "railEntry": {"x": entry_x, "y": Y_RAIL, "z": 0.0, "dir": [out_dx, 0], "side": "east" if out_dx > 0 else "west", "note": "drawn frame; the spur joins the siding here"},
              "intakeTier": t_in, "intakeCapacity": next(r_ for t_, r_, _ in ctx.tiers if t_ == t_in), "intakeUse": round(rin_all / next(r_ for t_, r_, _ in ctx.tiers if t_ == t_in), 3),
              "overflow": {"bay": next(b["tag"] for b in bays if b["overflow"]), "then": "SINK-1 (AWESOME Sink, on a Power Switch)" if sink_on else "the intake backs up",
                           "sinkMW": SINK_MW if sink_on else 0.0,
                           "note": "a full bay passes its item on; the overflow bay takes anything; when it is full the line runs on to the sink. "
                                   "With a second module, re-route this line from the sink to module 2's intake (its overflow then goes to the sink)"},
              "expansion": ({"plot": "rail side, mirrored", "drawn": dict(zip(("x0", "x1", "y0", "y1"), exp)),
                             "note": "HM-1 #2: the same design for other items; its intake fed by module 1's overflow line and by its own collector belts"} if exp else None),
              "sides": {"rail": "north as drawn, south as built", "trucks": "south as drawn, north as built"}}
    facility = {"origin": {"worldX": round(ox, 2), "worldY": round(oy, 2), "note": "site point = building centre; at yaw 0 local x = world x - worldX, local y = worldY - world y; else turned by meta.facility.world.yaw about this point"},
                "ports": ports + [{"id": "P-IN-POWER", "dir": "in", "item": None, "rate": pw, "mode": "power", "x": x0s - 2.0, "y": 30.0, "z": 0.0, "link": None}],
                "power": {"producedMW": 0.0, "consumedMW": pw, "exportMW": -pw, "note": "the docks (station, platforms, truck stations); lights and the WCS computer wired by hand"},
                "storage": storage, "handPlaced": hand, "wcsSwap": swap, "terminal": term, "module": module, "site": site_works, "worldPad": pad,
                "docks": {"platforms": len(fps), "truckStations": len(tss), "beltIntakes": sum(1 for p in ports if p["mode"] == "belt")}}
    stats = {"building": {"lengthM": L, "widthM": W, "heightM": H, "floors": len(floors)},
             "floors": [{"id": f["id"], "name": f["name"], "ffl": f["ffl"], "height": f["height"], "machines": len(f["machines"]), "powerMW": f["powerMW"], "walk": f["walk"]} for f in floors],
             "elements": {k: sum(len(f[k]) for f in floors) for k in ("machines", "nodes", "belts", "lifts", "pipes", "fluidNodes", "rails")},
             "walkable": not any(f["walk"].get("unreachable") for f in floors),
             "tiles": {"designer": designer, "sizeM": S, "count": len(tiles),
                       "couplings": {k: sum(1 for c in couplings if c["kind"] == k) for k in ("belt", "pipe", "rail", "power", "lift")}}}
    title = f"{site['id']} hub module HM-1/{size}: {nst} storage floor{'s' if nst > 1 else ''}, {len(bays)} bays ({module['itemBays']} items, {module['spareBays']} spare, 1 overflow)"
    return {"meta": {"project": site["id"], "title": title, "rev": "A", "units": "m", "target": None, "ratePerMin": None,
                     "facility": {"kind": "storage", "id": site["id"], "site": site["id"], "biome": site.get("biome"), "module": "HM-1",
                                  "tier": tl["tier"], "mam": tl["mam"], "unlocks": ctx.basis, "designer": designer,
                                  "origin": {k: facility["origin"][k] for k in ("worldX", "worldY")},
                                  "world": {"x": site["x"], "y": site["y"], "z": site["z"], "yaw": yaw,
                                            "note": "yaw: counter-clockwise on the map (north up); in the game turn the blueprints by 360 - yaw (the game's yaw runs clockwise)"}},
                     "conventions": {"origin": "slab SW corner", "axes": "X east, Y north, Z up", "machineYaw": "0 = as in buildings.json (inputs on -Y)",
                                     "laneZ0": Z_ST, "portZ": 5.0, "beltPortLift": "none: belts at the containers' upper ports", "pipePort": "face point"}},
            "building": {"length": L, "width": W, "height": H, "core": [0, 16], "header": [0, 0], "rows": [0, L], "rackY": 0.0, "archetype": "hub module"},
            "site": {"cells": 1, "pitchM": L, "arrangement": "single facility", "offsetsM": [[0.0, 0.0, 0.0]]},
            "floors": floors, "stair": stair, "tiles": tiles, "couplings": couplings, "streams": [], "flows": [], "steps": [], "raw": [],
            "facility": facility, "stats": stats, "issues": issues}
