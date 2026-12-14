"""Process blocks (docs/13 principles 1-3): an open-air, one-floor standard block for any solver plan (schema 2), the
route for plans a hall cannot take (fluid streams, multi-product steps, machines without hall port data).
Usage: python3 -I block.py <sf-game-data.json> <masterplan.json> <outdir> --site <F-ID>              (base mode)
       python3 -I block.py <sf-game-data.json> --plan <plan.json> <outdir> [--tier N --mam X | --unlocks F]
                                                                                                     (standalone)
Writes <outdir>/layout.json (layout.json schema + the facility extensions, meta.facility.kind 'block') and
<outdir>/gates.json (G1 plan + G2 facility). In base mode the plan is the master plan's plans/<F-ID>.json, the unlock basis
is the master plan's meta.unlocks, and the site's links, own nodes, water, external inputs, deliveries and overflow shape
the docks; standalone, the plan's raw inputs come in at intake ports and the outputs go to the output dock.

Why a fixed standard block and not the hall optimizer: blocks are copied exactly, not enlarged (principle 3); fluids
stay low and near their source (10 m of head); layout.py assumes one product per step, belts only and walled halls, so
fluids are never put into multi-floor halls.

Layout (local metres, origin at the slab's SW corner, x east, y north, z up; layout.py and facility.py conventions):
  - cells: one per plan step, its machines in a row along x at the measured pitch (Refinery 10 m from buildings.json;
    hall machines from layout.PORTS with 2 m between them; packed machines get a 3 m aisle after every second one, so
    every machine has an aisle or the cell's end beside it); every machine's inputs face south (-y), outputs north.
    Cells go in stream order (plan level) from the intake end (the end beside the block's own nodes, else west) to the
    dock end, and are packed so no cell straddles a designer tile cut (facility.clear_of_edges).
  - docks are cells too: the input dock (a storage container per solid external input, a Fluid Buffer per fluid one;
    outputs north) and the output dock (industrial storage per delivered or exported item sized for 30-60 min, the
    overflow storage, an AWESOME Sink for 'sink' by-products, storage for 'store'; inputs south).
  - one item line per item: its sources (producer cells, the intake edge, the input dock) join in the gap just upstream
    of its first consumer, then one lane (belt, overhead) or header (pipe, ground) runs past every consumer port to the
    dock. Sources join in order: a by-product first (the line starts with it), then the make-up from producers, then the
    intake, then external inputs (mergers on belts, Cross junctions on pipes). A line with machine consumers and a dock
    outlet puts a Smart Splitter (overflow) ahead of the manifold so the machines are fed first.
  - bands: south of the machine row the input lanes (overhead belts, track t at z 5 + 1.5 t, y 2 m apart) and the input
    headers (pipes at z 1.75 with Cross junctions 3 m out of the ports; a header rises to 3.5 m over each aisle between the
    machines, so the aisle stays open to the floor south of the bands); north of it the output collectors (belts) and
    pipe collectors. Tracks are assigned by interval packing; a producer's collector crosses to the south band in a channel
    (a slot 2 m wide in a gap between cells): belts change height in the gap (a lift), and a pipe that must cross another
    pipe rises 1.75 m (z 3.5) and stays within the 10 m source head.
  - a valve limits a make-up (water extractors) that could give more than the net need (by-product loops stay fed).
  - own nodes: the miner is placed by hand on the node, with a hand-routed handoff belt to the intake port; water: hand-
    placed extractors at factory.water.at with a hand-routed main (fluid.py) kept 1 m from the handoffs, and a chain of
    hand-placed pumps on its climb when the rise is over the 10 m source head (fluid.pump_chain).
  - power: Mk1 poles on the north strip (two machines each), a head pole for the grid tie-in (P-IN-POWER) and hand-placed
    poles at the miner and the extractors.
  - node-anchored origin (a block with own nodes): the intake end sits beside the node, the block extends toward the site
    point; meta.facility.origin.anchored = true (siteplan.py keeps it).
Gates: G1 plan (verify.g1) and G2 facility (facility.check + check() below: every port of every recipe connected; pipe tiers
in the basis and within capacity; every pump within the head below it and every network's top within the last head
(fluid.head_check); Cross junctions at most 4 pipes; every pipe network balances; every by-product loop closed and every
output (delivered, docked, stored, sunk) reaches its unit at the output dock; machine counts, recipes and clocks equal the
plan; power = plan + miners + extractors + pumps within 5 %; no pipe crossing, 1 m clearance between pipes and other runs;
hand-routed runs 1 m from the rest (a warning); the walk test, a hard check for blocks, counts ground belts, pipes and
fluid nodes below 2.5 m: packed machines get an aisle after every second one, and ground pipes rise over aisles).
Footprints of machines without measurements are estimates (buildings.json calibrated flags); nothing here is calibrated in
the game (docs/07).
"""
import json, math, os, shutil, sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import facility as FA  # noqa: E402
import fluid as FL  # noqa: E402
import layout as LY  # noqa: E402
import techlevel  # noqa: E402

B = FA.B
Z0, DZ = 5.0, 1.5          # overhead belt tracks: z = Z0 + DZ x track
DY = 2.0                   # belt track pitch in y
PIPE_LEG = 1.5             # 1 m junction trim plus 0.5 m of straight pipe before a riser
PIPE_PITCH = PIPE_LEG + 1.0  # retain 1 m clearance from the neighbouring pipe
PZ, HOP = 1.75, 3.5        # ground pipes; a pipe that crosses another rises 1.75 m
SLOT = 2.0                 # channel pitch in a gap
GAP_MIN = 4.0              # walkway between cells
WALK = 3.0                 # aisle after every second machine of a packed cell (refineries at their 10 m pitch)
AISLE_MIN = 1.5            # an aisle at least this wide between two machines is a walkway: ground pipes pass over it
EDGE = 0.5                 # intake / dispatch runs start 0.5 m inside the slab edge
HALL_CAL = {"Smelter": True, "Constructor": True, "Assembler": True, "Foundry": False, "Manufacturer": False}
RANK = {"byproduct": 0, "product": 1, "intake": 2, "external": 3}
SMART = "Build_ConveyorAttachmentSplitterSmart_C"
STACK_DEFAULT = 100


class BlockError(Exception):
    pass


def opt(argv, k, d):
    return argv[argv.index(k) + 1] if k in argv else d


def r3(v):
    return round(v, 3)


def dedupe(pts):
    out = [list(map(r3, pts[0]))]
    for p in pts[1:]:
        q = list(map(r3, p))
        if any(abs(a - b) > 1e-6 for a, b in zip(q, out[-1])):
            out.append(q)
    return out


def short(item):
    return "".join(c for c in item.upper().replace(" ", "-") if c.isalnum() or c == "-")


# ---------------------------------------------------------------- machines
def yaw_south(cls):
    """Yaw that turns a buildings.json machine's inputs to face south (-y)."""
    nb = B[cls].get("normals", {})
    ns = (nb.get("belt", {}).get("in") or []) + (nb.get("pipe", {}).get("in") or [])
    if not ns:
        return 0
    nx, ny = sum(n[0] for n in ns), sum(n[1] for n in ns)
    for yaw in (0, 90, 180, 270):
        rx, ry = FA.rot(nx, ny, yaw)
        if ry < 0 and abs(rx) < abs(ry):
            return yaw
    return 0


def yaw_to(cls, kind, io, want):
    """Yaw that turns the first `kind` `io` connector of a buildings.json class to face `want` (a unit vector)."""
    nb = ((B[cls].get("normals") or {}).get(kind) or {}).get(io) or [[0, 1 if io == "out" else -1]]
    for yaw in (0, 90, 180, 270):
        rx, ry = FA.rot(nb[0][0], nb[0][1], yaw)
        if (rx, ry) == tuple(want):
            return yaw
    return 0


def machine_kind(step):
    if step["machineClass"] in B and B[step["machineClass"]].get("role") == "process":
        return "table"
    if step["machine"] in LY.PORTS:
        return "hall"
    raise BlockError(f"{step['item']}: {step['machine']} ({step['machineClass']}) has no port data in buildings.json or layout.PORTS "
                     "(Blender, Packager, Particle Accelerator, Converter and Quantum Encoder come with WP6/WP7)")


def footprint(step):
    if machine_kind(step) == "table":
        b = B[step["machineClass"]]
        yaw = yaw_south(step["machineClass"])
        return (b["w"], b["l"], b["h"]) if yaw % 180 == 0 else (b["l"], b["w"], b["h"])
    return tuple(step["footprint"])


def pitch_of(step):
    w = footprint(step)[0]
    return float(w) if machine_kind(step) == "table" else w + 2.0   # refineries pack at 10 m (#10013, #11488)


def place_machine(tag, step, x, y_in, issues):
    cls, name = step["machineClass"], step["machine"]
    n = step["machines"]
    kw = dict(item=step["item"], recipe=step["recipeClass"], recipePath=LY.recipe_path(name, step["recipeClass"], issues), clock=step["clock"],
              powerMW=round(step["powerMW"] / n, 3), step=step["item"])
    if step.get("variablePower"):
        kw["variablePower"] = step["variablePower"]
    if machine_kind(step) == "table":
        b = B[cls]
        yaw = yaw_south(cls)
        w, l, h = footprint(step)
        m = FA.mk(tag, cls, x, y_in + l / 2, yaw, **kw)
        m["machine"] = name
        m["portsFrom"] = "buildings.json"
    else:
        w, l, h = footprint(step)
        cy = y_in + l / 2
        P = LY.PORTS[name]
        m = {"tag": tag, "class": cls, "machine": name, "role": "process", "x": r3(x), "y": r3(cy), "z": 0.0, "yaw": 0, "w": w, "l": l, "h": h,
             "calibrated": HALL_CAL.get(name, False), "portsFrom": "layout.PORTS", **kw}
        m["in"] = [{"x": r3(x + px), "y": r3(cy + py), "z": LY.PORT_Z, "face": [r3(x + px), r3(cy - l / 2)], "normal": [0, -1], "conn": f"Input{k}"}
                   for k, (px, py) in enumerate(P["in"])]
        m["out"] = [{"x": r3(x + px), "y": r3(cy + py), "z": LY.PORT_Z, "face": [r3(x + px), r3(cy + l / 2)], "normal": [0, 1], "conn": f"Output{k}"}
                    for k, (px, py) in enumerate(P["out"])]
        m["pipeIn"], m["pipeOut"] = [], []
    return m


def assign_io(step, m):
    """Recipe items onto the machine's ports: solids on belt ports, fluids on pipe ports, in plan order. Rates per machine."""
    n = step["machines"]
    sin = [i for i in step["inputs"] if not i.get("fluid")]
    fin = [i for i in step["inputs"] if i.get("fluid")]
    prods = step.get("products") or [{"item": step["item"], "perMin": step["ratePerMin"], "fluid": False}]
    sout = [p for p in prods if not p.get("fluid")]
    fout = [p for p in prods if p.get("fluid")]
    for what, have, need in (("belt inputs", m["in"], sin), ("pipe inputs", m["pipeIn"], fin), ("belt outputs", m["out"], sout), ("pipe outputs", m["pipeOut"], fout)):
        if len(need) > len(have):
            raise BlockError(f"{step['item']}: the recipe needs {len(need)} {what}, {step['machine']} has {len(have)}")
    m["io"] = {"in": [{"item": i["item"], "rate": r3(i["perMin"] / n)} for i in sin], "pipeIn": [{"item": i["item"], "rate": r3(i["perMin"] / n)} for i in fin],
               "out": [{"item": p["item"], "rate": r3(p["perMin"] / n)} for p in sout], "pipeOut": [{"item": p["item"], "rate": r3(p["perMin"] / n)} for p in fout]}


def shift_y(m, dy):
    m["y"] = r3(m["y"] + dy)
    for k in ("in", "out", "pipeIn", "pipeOut"):
        for p in m.get(k, []):
            p["y"] = r3(p["y"] + dy)
            p["face"] = [p["face"][0], r3(p["face"][1] + dy)]


# ---------------------------------------------------------------- inputs
def item_meta(gd):
    allI = {**gd.get("resources", {}), **gd["items"]}
    by = {v.get("displayName"): v for v in allI.values()}
    stack = lambda it: (by.get(it) or {}).get("stackSize") or STACK_DEFAULT
    fluid = lambda it: ((by.get(it) or {}).get("form") or "solid") != "solid"
    sinkable = lambda it: bool((by.get(it) or {}).get("sinkPoints"))
    return stack, fluid, sinkable


def order_steps(plan, local_items, external_items):
    """Stream order from the intake end. Up to 8 steps: the order with the shortest streams (the x-span of every item
    line: its sources, the intake end for raw inputs, the docks for deliveries and external inputs, and its consumers;
    pipes count 1.5 x), ties broken by plan level, steps fed by the block's own nodes first, steps fed by the input dock
    last. More steps: that level order."""
    import itertools
    idx = {s["item"]: k for k, s in enumerate(plan["steps"])}

    def key(s):
        ins = {i["item"] for i in s["inputs"]}
        return (s.get("level", 1), -len(ins & local_items), len(ins & external_items), idx[s["item"]])
    base = sorted(plan["steps"], key=key)
    if len(base) > 8 or len(base) < 2:
        return base
    width = {s["item"]: (s["footprint"][0] + 2.0) * s["machines"] + 4.0 for s in base}
    raw = {r["item"] for r in plan.get("raw", [])} | local_items
    out = {p["item"] for p in plan.get("products", [])} | {e["item"] for e in plan.get("exports", [])}
    items = defaultdict(lambda: {"src": [], "use": [], "fluid": False})
    for s in base:
        for i in s["inputs"]:
            items[i["item"]]["use"].append(s["item"]); items[i["item"]]["fluid"] |= bool(i.get("fluid"))
        for p in s.get("products") or [{"item": s["item"]}]:
            items[p["item"]]["src"].append(s["item"]); items[p["item"]]["fluid"] |= bool(p.get("fluid"))

    def cost(order):
        x, pos = 0.0, {}
        for s in order:
            pos[s["item"]] = x + width[s["item"]] / 2
            x += width[s["item"]]
        c = 0.0
        for it, d in items.items():
            xs = [pos[a] for a in d["src"] + d["use"]] + ([0.0] if it in raw else []) + ([x + 6.0] if it in out or it in external_items else [])
            c += (max(xs) - min(xs)) * (1.5 if d["fluid"] else 1.0)
        return round(c, 3)
    rank = {s["item"]: k for k, s in enumerate(base)}
    best = min(itertools.permutations(base), key=lambda o: (cost(o), [rank[s["item"]] for s in o]))
    return list(best)


# ---------------------------------------------------------------- the block
def build(gd, plan, ctx, designer, site=None, links=(), meta_mp=None, title=None):
    tl = ctx.tl
    issues = ctx.issues
    stack, is_fluid, sinkable = item_meta(gd)
    S = FA.DES.get(designer or "Mk1", 32.0)
    site = site or {}
    sid = site.get("id") or f"BLOCK-{short(plan['target'])}"
    base_mode = bool(site.get("id"))
    links = [l for l in links if l.get("mode") != "power"]
    in_links = [l for l in links if l["to"] == sid]
    out_links = [l for l in links if l["from"] == sid]
    local_nodes = [n for n in site.get("nodes", []) if n.get("local")]
    external = {e["item"]: e for e in plan.get("external", [])}
    ext_meta = site.get("external") or {}
    have = tl["buildings"]
    cont = "Build_StorageContainerMk2_C" if "Build_StorageContainerMk2_C" in have else "Build_StorageContainerMk1_C"
    tank = "Build_IndustrialTank_C" if "Build_IndustrialTank_C" in have else "Build_PipeStorageTank_C"
    smart = SMART in have

    # ---- sources at the intake end: links, own nodes, water, or plain intake ports (standalone)
    intake = defaultdict(list)     # item -> [{"via", "rate", ...}]
    raw_rate = {r["item"]: r["perMin"] for r in plan.get("raw", [])}
    for n in local_nodes:
        intake[n["item"]].append({"via": "node", "node": n, "rate": n["rate"]})
    for l in in_links:
        for it in l["items"]:
            intake[it["item"]].append({"via": "link", "link": l, "rate": it["rate"], "mode": l["mode"]})
    water = site.get("water")
    if water and "Water" in raw_rate:
        intake["Water"].append({"via": "water", "water": water, "rate": water["perMin"]})
    for it, q in raw_rate.items():
        if it in intake:
            continue
        if it == "Water":   # standalone: extractors placed by hand on open water near the intake end (assumption)
            intake[it].append({"via": "water", "water": None, "rate": q})
        else:
            intake[it].append({"via": "port", "rate": q})
            if base_mode:
                issues.append(f"intake: no link or own node brings {it} {q:g}/min to {sid}: an intake port without a supply")
    local_items = {n["item"] for n in local_nodes}

    # ---- elements in stream order: process cells, then the input dock and the output dock
    steps = order_steps(plan, local_items, set(external))
    elems = []
    tagseq = defaultdict(int)
    for s in steps:
        machine_kind(s)
        pitch = pitch_of(s)
        if "machineAisleM" in site:
            gap = float(site["machineAisleM"])
            if not math.isfinite(gap) or not AISLE_MIN <= gap <= 10:
                raise ValueError("machineAisleM must be between 1.5 and 10 metres")
            pitch = max(pitch, footprint(s)[0] + gap)
        elems.append({"kind": "cell", "step": s, "n": s["machines"], "pitch": pitch, "fp": footprint(s)})
    # output dock: delivered products, exports, overflow
    dock_out = []    # {"item", "rate", "kind": deliver|dock|sink|store|overflow, "fluid"}
    for p in plan.get("products", []):
        dock_out.append({"item": p["item"], "rate": p["perMin"], "kind": "deliver"})
    for e in plan.get("exports", []):
        dock_out.append({"item": e["item"], "rate": e["perMin"], "kind": e.get("to", "dock")})
    for it in site.get("overflow") or []:
        if not any(d["item"] == it for d in dock_out):
            dock_out.append({"item": it, "rate": 0.0, "kind": "overflow"})
    units_out = []
    for d in dock_out:
        fl = is_fluid(d["item"])
        if d["kind"] == "sink" and not fl and sinkable(d["item"]) and "Build_ResourceSink_C" in have:
            units_out.append(dict(d, cls="Build_ResourceSink_C", count=1, fluid=False))
            continue
        if d["kind"] == "sink":
            issues.append(f"dock: {d['item']} cannot go to an AWESOME Sink here ({'fluid' if fl else 'not sinkable or no sink unlocked'}): stored instead")
        cls = tank if fl else cont
        b = B[cls]
        cap1 = (b.get("capacityM3") or (2400 if cls == "Build_IndustrialTank_C" else 400)) if fl else b.get("slots", 24) * stack(d["item"])
        hours = 1.0 if d["kind"] != "store" else float((site.get("waste") or {}).get("hours", 2))
        need = max(d["rate"], 1e-9) * 60.0 * hours if d["kind"] != "overflow" else cap1
        count = max(1, math.ceil(need / cap1 - 1e-9))
        if count > 4:
            issues.append(f"storage: {d['item']} dock capped at 4 x {b['name']} ({4 * cap1:.0f}, {4 * cap1 / max(d['rate'], 1e-9):.0f} min)")
            count = 4
        units_out.append(dict(d, cls=cls, count=count, fluid=fl, capacity=cap1 * count))
    units_in = []
    for it, e in external.items():
        fl = is_fluid(it)
        cls = tank if fl else cont
        b = B[cls]
        em = ext_meta.get(it, {})
        stock = em.get("stock") or e["perMin"] * 30.0
        if not fl:
            stock = math.ceil(stock - 1e-9)
        cap1 = (b.get("capacityM3") or 400) if fl else b.get("slots", 24) * stack(it)
        count = min(4, max(1, math.ceil(stock / cap1 - 1e-9)))
        units_in.append({"item": it, "rate": e["perMin"], "cls": cls, "count": count, "fluid": fl, "stock": stock, "note": em.get("note"), "capacity": cap1 * count})
    if units_in:
        elems.append({"kind": "dock-in", "units": units_in})
    if units_out:
        elems.append({"kind": "dock-out", "units": units_out})
    nE = len(elems)

    # intake end: beside the own nodes (toward the site point), else west
    if local_nodes and site.get("x") is not None:
        nx_ = sum(n["x"] for n in local_nodes) / len(local_nodes)
        intake_east = nx_ > site["x"] + 1e-6
    else:
        intake_east = False
    sgn = -1 if intake_east else 1        # travel direction along x (intake -> docks)

    # ---- item lines
    lines = {}

    def line(it):
        if it not in lines:
            lines[it] = {"item": it, "fluid": is_fluid(it), "consumers": [], "sources": [], "dock": [], "dispatch": []}
        return lines[it]
    for ei, e in enumerate(elems):
        if e["kind"] == "cell":
            s = e["step"]
            for i in s["inputs"]:
                line(i["item"])["consumers"].append({"elem": ei, "rate": i["perMin"]})
            prods = s.get("products") or [{"item": s["item"], "perMin": s["ratePerMin"]}]
            for p in prods:
                line(p["item"])["sources"].append({"kind": "product" if p["item"] == s["item"] else "byproduct", "elem": ei, "rate": p["perMin"]})
        elif e["kind"] == "dock-in":
            for u in e["units"]:
                line(u["item"])["sources"].append({"kind": "external", "elem": ei, "rate": u["rate"]})
        else:
            for u in e["units"]:
                line(u["item"])["dock"].append({"elem": ei, "unit": u})
    for it, srcs in intake.items():
        for src in srcs:
            line(it)["sources"].append(dict(src, kind="intake", elem=-1))
    for it, L_ in lines.items():
        L_["sources"].sort(key=lambda s: (RANK[s["kind"]], s["elem"]))
        cons = [c["elem"] for c in L_["consumers"]] + [d["elem"] for d in L_["dock"]]
        if not cons:
            raise BlockError(f"{it}: produced but neither consumed nor sent to a dock (the plan has no outlet for it)")
        if not L_["sources"]:
            raise BlockError(f"{it}: consumed but nothing supplies it (no producer, intake or input dock)")
        L_["first"] = min(cons)
        L_["last"] = max(cons)
        L_["rate"] = r3(sum(s["rate"] for s in L_["sources"]))
        L_["overflow"] = bool(L_["consumers"]) and bool(L_["dock"])
        if L_["overflow"] and not L_["fluid"] and not smart:
            issues.append(f"overflow: {it} feeds machines and a dock, but no Smart Splitter is unlocked: a plain splitter sends the dock a share")
        for l in out_links:
            if any(x["item"] == it for x in l["items"]):
                L_["dispatch"].append(l)
    # each line: the slots it needs in its join gap (upstream of its first consumer), in travel order
    gaps = defaultdict(list)       # gap index g (0 = intake zone, k = between element k-1 and k) -> [slot]
    for it, L_ in sorted(lines.items(), key=lambda kv: (kv[1]["first"], kv[0])):
        g = L_["first"]
        srcs = L_["sources"]
        L_["start"] = "edge" if srcs[0]["kind"] == "intake" else "slot"
        for k, src in enumerate(srcs):
            if k == 0 and src["kind"] == "intake":
                src["joins"] = "start-edge"
                continue
            src["joins"] = "start" if k == 0 else ("merger" if not L_["fluid"] else "junction")
            src["slot"] = {"line": it, "role": "channel" if src["kind"] != "intake" else "feeder", "src": k}
            gaps[g].append(src["slot"])
        if L_["overflow"] and not L_["fluid"]:
            L_["smartSlot"] = {"line": it, "role": "smart"}
            gaps[g].append(L_["smartSlot"])

    # ---- x placement: elements and gaps along x (travel direction sgn), tile cuts avoided
    xorder = []      # ("gap", g) / ("elem", ei)
    for ei in range(nE):
        xorder.append(("gap", ei))
        xorder.append(("elem", ei))
    xorder.append(("gap", nE))
    if intake_east:
        xorder.reverse()
    cur = 0.0
    gap_span = {}
    for kind, i in xorder:
        if kind == "gap":
            slots = gaps.get(i, [])
            if sgn < 0:
                slots = list(reversed(slots))   # travel order runs west: the upstream slot is the east one
            lo = cur
            edge_room = 2.5 if (i == 0) else (1.0 if i == nE else 0.0)
            if i == 0 and not intake_east:
                cur += edge_room
            x = cur + 2.0
            for sl in slots:
                x = FA.clear_of_edges(x, 0.0, S, 1.25)
                sl["x"] = r3(x)
                x += SLOT
            end = (x if slots else cur + 2.0)
            width_min = GAP_MIN if 0 < i < nE else 2.0
            cur = max(end, lo + width_min + (edge_room if (i == 0 and not intake_east) else 0.0))
            if i == 0 and intake_east or i == nE and not intake_east:
                cur += edge_room
            gap_span[i] = (lo, cur)
        else:
            e = elems[i]
            if e["kind"] == "cell":
                # machines in a row at the measured pitch; a machine never straddles a tile cut (it moves on to the
                # next tile), the cell may
                # packed machines (no aisle at their pitch) get a WALK m aisle after every second one, so each has an
                # aisle or the cell's end on one side (the walk test: ground pipes close off a packed row)
                n, P, w = e["n"], e["pitch"], e["fp"][0]
                packed = P - w < AISLE_MIN - 1e-6
                xs, c = [], cur
                for k in range(n):
                    c = FA.clear_of_edges(c, w, S, 1.0)
                    xs.append(c + w / 2)
                    c += P
                    if packed and k % 2 == 1 and k < n - 1:
                        c += WALK
                lo, hi = xs[0] - w / 2, xs[-1] + w / 2
                e["aisles"] = [(r3(a + w / 2), r3(b - w / 2)) for a, b in zip(xs, xs[1:]) if b - a - w >= AISLE_MIN - 1e-6]
                if sgn < 0:
                    xs = list(reversed(xs))      # machine order along the travel direction
                e["xs"], e["x0"], e["x1"] = xs, lo, hi
                cur = hi
            else:
                units = e["units"]
                xs = []
                c = cur
                for u in units:
                    b = B[u["cls"]]
                    u["xs"] = []
                    for _ in range(u["count"]):
                        c = FA.clear_of_edges(c, b["w"], S, 1.0)
                        u["xs"].append(c + b["w"] / 2)
                        c += b["w"] + 2.0
                e["x0"], e["x1"] = cur, c - 2.0
                cur = c - 2.0
                if sgn < 0:
                    for u in units:
                        u["xs"] = list(reversed(u["xs"]))
    L = FA.ceil8(cur + 0.01)
    x_in_edge = (L - EDGE) if intake_east else EDGE        # intake runs start here
    x_dock_edge = EDGE if intake_east else (L - EDGE)      # dispatch runs end here

    # ---- machines (y_in = 0 for now)
    machines = []
    for ei, e in enumerate(elems):
        e["machines"] = []
        if e["kind"] == "cell":
            s = e["step"]
            base = s.get("tag") or "MC"
            for x in e["xs"]:
                tagseq[base] += 1
                m = place_machine(f"{base}-{100 + tagseq[base]}", s, x, 0.0, issues)
                assign_io(s, m)
                m["elem"] = ei
                e["machines"].append(m); machines.append(m)
        else:
            for u in e["units"]:
                u["tags"] = []
                for x in u["xs"]:
                    tagseq["ST"] += 1
                    b = B[u["cls"]]
                    tag = f"{'SK' if u['cls'] == 'Build_ResourceSink_C' else 'ST'}-{100 + tagseq['ST']}"
                    m = FA.mk(tag, u["cls"], x, b["l"] / 2, 0, item=u["item"], blockDock="in" if e["kind"] == "dock-in" else "out",
                              **({"powerMW": float(gd["buildings"][u["cls"]].get("powerConsumption") or 0)} if u["cls"] == "Build_ResourceSink_C" else {}))
                    q = r3(u["rate"] / u["count"])
                    if e["kind"] == "dock-out":
                        m["io"] = {"in": [] if u["fluid"] else [{"item": u["item"], "rate": q}], "pipeIn": [{"item": u["item"], "rate": q}] if u["fluid"] else [],
                                   "out": [], "pipeOut": []}
                    else:
                        m["io"] = {"in": [], "pipeIn": [], "out": [] if u["fluid"] else [{"item": u["item"], "rate": q}],
                                   "pipeOut": [{"item": u["item"], "rate": q}] if u["fluid"] else []}
                    m["elem"] = ei
                    e["machines"].append(m); machines.append(m); u["tags"].append(tag)

    def ports_of(ei, item, role):
        """(machine, port, rate) for every port of element ei carrying item in role (in, pipeIn, out, pipeOut), in travel order."""
        out = []
        for m in elems[ei]["machines"]:
            for k, io in enumerate(m["io"][role]):
                if io["item"] == item:
                    out.append((m, m[role][k], io["rate"], k))
        return out

    # ---- intervals per band (x only), then tracks
    def span(*xs):
        return (min(xs), max(xs))
    bands = {"SB": [], "NB": [], "SP": [], "NP": []}    # south/north belts/pipes: [{"iv": (x0, x1), "key", "min": track floor}]
    for it, L_ in lines.items():
        fl = L_["fluid"]
        roleI, roleO = ("pipeIn", "pipeOut") if fl else ("in", "out")
        cons_x = [p["x"] for c in {c["elem"] for c in L_["consumers"]} for (_, p, _, _) in ports_of(c, it, roleI)]
        dock_x = [p["x"] for d in L_["dock"] for (_, p, _, _) in ports_of(d["elem"], it, roleI)]
        L_["consX"], L_["dockX"] = cons_x, dock_x
        x_start = x_in_edge if L_["start"] == "edge" else L_["sources"][0]["slot"]["x"]
        ends = cons_x if (L_["overflow"] and not fl) else cons_x + dock_x
        L_["x0"] = x_start
        L_["x1"] = (max if sgn > 0 else min)(ends)
        L_["lane"] = {"key": ("lane", it), "iv": span(x_start, L_["x1"]), "min": 0}
        bands["SP" if fl else "SB"].append(L_["lane"])
        if L_["overflow"] and not fl:
            xo = L_["smartSlot"]["x"]
            L_["ovf"] = {"key": ("ovf", it), "iv": span(xo, *dock_x), "min": 0}
            bands["SB"].append(L_["ovf"])
        for k, src in enumerate(L_["sources"]):
            if src["kind"] == "intake":
                if src["joins"] != "start-edge":
                    src["iv"] = {"key": ("feed", it, k), "iv": span(x_in_edge, src["slot"]["x"]), "min": 0}
                    bands["SP" if fl else "SB"].append(src["iv"])
                continue
            pxs = [p["x"] for (_, p, _, _) in ports_of(src["elem"], it, roleO)]
            src["portX"] = pxs
            src["iv"] = {"key": ("coll", it, k), "iv": span(src["slot"]["x"], *pxs), "min": 0}
            bands["NP" if fl else "NB"].append(src["iv"])
        if L_["dispatch"] and not fl:
            pxs = [p["x"] for d in L_["dock"] for (_, p, _, _) in [(mm, mm["out"][0], 0, 0) for mm in elems[d["elem"]]["machines"] if mm["item"] == it]]
            L_["disp"] = {"key": ("disp", it), "iv": span(x_dock_edge, *pxs), "min": 0, "portX": pxs}
            bands["NB"].append(L_["disp"])
    # belt feeders run below the lane they join (they rise at their end and cross over the tracks between)
    for it, L_ in lines.items():
        for src in L_["sources"]:
            if src["kind"] == "intake" and src.get("iv") and not L_["fluid"]:
                src["iv"]["below"] = L_["lane"]

    def assign(band):
        ivs = band
        tracks = []    # per track: list of (x0, x1)
        order = sorted([v for v in ivs if v.get("below")], key=lambda v: v["iv"][0]) + sorted([v for v in ivs if not v.get("below")], key=lambda v: v["iv"][0])
        for v in order:
            lo = v.get("min", 0)
            if not v.get("below"):
                feeders = [w for w in ivs if w.get("below") is v]
                lo = max([lo] + [w["track"] + 1 for w in feeders])
            t = lo
            while True:
                while len(tracks) <= t:
                    tracks.append([])
                if all(v["iv"][1] + 1.0 < a or v["iv"][0] - 1.0 > b for a, b in tracks[t]):
                    break
                t += 1
            tracks[t].append(v["iv"]); v["track"] = t
        return len(tracks)
    ntr = {k: assign(v) for k, v in bands.items()}

    def occupied(band, x, tmin, tmax, skip=()):
        """The y of every pipe track strictly between tmin and tmax of the band that is used at x (a run there crosses it)."""
        yof = {"SP": lambda t_: ysp_(t_), "NP": lambda t_: ynp_(t_)}[band]
        return [yof(v["track"]) for v in bands[band] if v["key"] not in skip and tmin < v["track"] < tmax and v["iv"][0] - 0.6 <= x <= v["iv"][1] + 0.6]

    # ---- y: bands around the machine row (row south face y_in)
    def south_lift(m):
        return [p["y"] for p in m["in"]]

    def north_lift(m):
        return [p["y"] for p in m["out"]]
    all_m = machines
    lmax = max(m["l"] if m["yaw"] % 180 == 0 else m["w"] for m in all_m)
    ys_lift = [y for m in all_m for y in south_lift(m)]
    # The splitter's outlet occupies 1 m from its pivot. Leave at least
    # 1.5 m of actual belt to the first lift so items can clear the splitter.
    yb_s0 = min(ys_lift + [0.0]) - 2.5
    yb_s0 = min(yb_s0, -3.5)

    def touches(m, band):
        return any(v["iv"][0] - 1.0 <= m["x"] <= v["iv"][1] + 1.0 for v in bands[band])
    pin = [p["face"][1] for m in all_m for p in m["pipeIn"]]
    yp_s0 = min([y - 3.0 for y in pin] + [y - 1.5 for m in all_m if touches(m, "SP") for y in south_lift(m)] + [-2.0])
    yn_face = max((m["y"] + (m["l"] if m["yaw"] % 180 == 0 else m["w"]) / 2) for m in all_m)
    yb_n0 = max([yn_face + 3.0] + [y + 2.0 for m in all_m for y in north_lift(m)])
    pout = [p["face"][1] for m in all_m for p in m["pipeOut"]]
    yp_n0 = max([y + 3.0 for y in pout] + [y + 1.5 for m in all_m if touches(m, "NP") for y in north_lift(m)] + [yn_face + 2.0])
    ysb = lambda t: yb_s0 - DY * t
    ysp = lambda t: yp_s0 - PIPE_PITCH * t
    ynb = lambda t: yb_n0 + DY * t
    ynp = lambda t: yp_n0 + PIPE_PITCH * t
    zt = lambda t: Z0 + DZ * t
    south_min = min([ysb(ntr["SB"] - 1)] if ntr["SB"] else [yb_s0 + DY]) if ntr["SB"] else yb_s0 + DY
    if ntr["SP"]:
        south_min = min(south_min, ysp(ntr["SP"] - 1) - 1.0)
    y_in = math.ceil((-(south_min) + (2.0 if ntr["SP"] else 1.0)) * 2) / 2
    north_max = max([yn_face] + ([ynb(ntr["NB"] - 1)] if ntr["NB"] else []) + ([ynp(ntr["NP"] - 1)] if ntr["NP"] else []))
    W = FA.ceil8(y_in + north_max + 2.5)
    for m in all_m:
        shift_y(m, y_in)
    ysb_, ysp_, ynb_, ynp_ = (lambda t: ysb(t) + y_in), (lambda t: ysp(t) + y_in), (lambda t: ynb(t) + y_in), (lambda t: ynp(t) + y_in)
    y_mid = y_in + lmax / 2

    # ---- the floor
    hmax = max(m["h"] for m in all_m)
    f = FA.new_floor("Process block", L, W, math.ceil(max(hmax + 1.0, zt(max(ntr["NB"], ntr["SB"], 1)) + 2.0)), 1.5)
    f["door"] = {"x": x_dock_edge, "y": 1.0, "landing": "west" if not intake_east else "west"}
    for m in all_m:
        f["machines"].append(m)
    tall = [m for m in all_m if m["h"] + 1.0 > S + 1e-6]
    for m in tall:   # taller than the designer cube: on the slab, by hand
        m.update(handPlaced=True, onSlab=True, reason=f"{m['h']:g} m tall: more than the {designer or 'Mk1'} designer cube ({S:g} m); place on the slab by hand")
    ports = []

    def belt(bid, kind, item, rate, pts, stream, **kw):
        b = FA.belt(f, bid, kind, item, rate, dedupe(pts), ctx, stream=stream, **kw)
        return b

    def node(kind, x, y, z, lane, stream, **kw):
        n = {"kind": kind, "x": r3(x), "y": r3(y), "z": r3(z), "lane": lane, "stream": stream, **kw}
        f["nodes"].append(n)
        return n

    def lift(kind, x, y, z0, z1, rate, tag, port, item):
        f["lifts"].append({"kind": kind, "x": r3(x), "y": r3(y), "z0": z0, "z1": r3(z1), "dir": "down" if kind == "drop" else "up", "tier": ctx.tier(rate),
                           "machine": tag, "port": port, "item": item})

    def pipe(pid, kind, fluid, rate, pts, stream, **kw):
        return FL.pipe(f, pid, kind, fluid, r3(rate), dedupe(pts), ctx, stream=stream, **kw)

    def ns_pipe(x, y0, y1, hop):
        """A north-south pipe run at x from y0 to y1 (z 1.75). When it crosses other pipes (hop: their y) it rises to 3.5 m
        and comes back down. Leave room for junction connectors and 1 m from crossed pipes."""
        if not hop:
            return [[x, y0, PZ], [x, y1, PZ]]
        s_ = 1.0 if y1 > y0 else -1.0
        a0 = min(PIPE_LEG, max(0.0, min(abs(y - y0) for y in hop) - 1.0))
        a1 = min(PIPE_LEG, max(0.0, min(abs(y1 - y) for y in hop) - 1.0))
        return [[x, y0, PZ], [x, y0 + s_ * a0, PZ], [x, y0 + s_ * a0, HOP], [x, y1 - s_ * a1, HOP], [x, y1 - s_ * a1, PZ], [x, y1, PZ]]

    # aisles between the machines of a cell are walkways: a ground pipe that spans one rises over it (a gate)
    aisles = sorted(a for e in elems if e["kind"] == "cell" for a in e.get("aisles", []))
    busy = sorted({r3(p["x"]) for m in all_m for k in ("in", "out", "pipeIn", "pipeOut") for p in m.get(k, [])})

    def riser_x(edge, inward):
        """x of a gate riser in front of the machine beside the aisle: 1.5 m in (else 1, 2, 0.6, 2.5 m), at least 1.1 m from
        every port (drops, lane-outs and lifts stand there) and with no port between it and the aisle."""
        for d in (1.5, 1.0, 2.0, 0.6, 2.5):
            x = edge + inward * d
            if all(abs(x - b) >= 1.1 for b in busy) and not any(min(x, edge) < b < max(x, edge) for b in busy):
                return x
        return None

    def gate(pts):
        """An x-running ground pipe (z 1.75) that spans an aisle rises to 3.5 m over it (1.5 m below the lowest belt), its
        risers in front of the machines on either side, so the aisle stays open to the floor south of the bands.
        Returns (points, gated spans [(x0, x1)])."""
        if not aisles:
            return pts, []
        out, spans = [pts[0]], []
        for a, b in zip(pts, pts[1:]):
            if abs(a[1] - b[1]) < 1e-6 and abs(a[2] - PZ) < 1e-6 and abs(b[2] - PZ) < 1e-6 and abs(a[0] - b[0]) > 1e-6:
                s_ = 1.0 if b[0] > a[0] else -1.0
                lo, hi = min(a[0], b[0]), max(a[0], b[0])
                for g0, g1 in sorted(aisles, key=lambda g: s_ * g[0]):
                    xa, xb = riser_x(g0, -1.0), riser_x(g1, 1.0)
                    if xa is None or xb is None or not (lo + 0.5 < xa and xb < hi - 0.5):
                        continue
                    if s_ < 0:
                        xa, xb = xb, xa
                    out += [[xa, a[1], PZ], [xa, a[1], HOP], [xb, a[1], HOP], [xb, a[1], PZ]]
                    spans.append((min(xa, xb), max(xa, xb)))
            out.append(b)
        return out, spans
    gates = []

    rec_lines = []
    for it, L_ in sorted(lines.items(), key=lambda kv: (kv[1]["first"], kv[0])):
        fl = L_["fluid"]
        st = f"S-{short(it)}"
        roleI, roleO = ("pipeIn", "pipeOut") if fl else ("in", "out")
        t = L_["lane"]["track"]
        rec = {"item": it, "fluid": fl, "rate": L_["rate"], "stream": st, "sources": [], "consumers": [], "dock": []}
        lane_id = f"{'H' if fl else 'LN'}-{short(it)}"
        rec["lane"] = lane_id
        yl = ysp_(t) if fl else ysb_(t)
        zl = PZ if fl else zt(t)
        x0 = L_["x0"]
        # consumer ports in travel order
        cons = []
        for ei in sorted({c["elem"] for c in L_["consumers"]}):
            cons += ports_of(ei, it, roleI)
        cons.sort(key=lambda c: sgn * c[1]["x"])
        dockp = []
        for d in L_["dock"]:
            dockp += ports_of(d["elem"], it, roleI)
        dockp.sort(key=lambda c: sgn * c[1]["x"])
        manifold = cons if (L_["overflow"] and not fl) else cons + dockp
        x_end = manifold[-1][1]["x"]
        # --- intake start at the edge
        if L_["start"] == "edge":
            src = L_["sources"][0]
            pid = f"P-IN-{short(it)}" + (f"-{len([p for p in ports if p['item'] == it]) + 1}" if any(p["item"] == it and p["dir"] == "in" for p in ports) else "")
            x_a, x_b = x_in_edge, x_in_edge + sgn * 2.0
            if fl:
                pipe(f"{lane_id}-IN", "intake", it, src["rate"], [[x_a, yl, PZ], [x_b, yl, PZ]], st, **{"from": {"port": pid}, "to": {"pipe": lane_id}})
            else:
                belt(f"{lane_id}-IN", "intake", it, src["rate"], [[x_a, yl, zl], [x_b, yl, zl]], st, link=(src.get("link") or {}).get("id"))
            ports.append({"id": pid, "dir": "in", "item": it, "rate": r3(src["rate"]), "mode": src.get("mode") or ("pipe" if fl else "belt"),
                          "x": r3(x_a), "y": r3(yl), "z": r3(zl), "link": (src.get("link") or {}).get("id"), "via": src["via"],
                          **({"node": src["node"]["id"]} if src["via"] == "node" else {})})
            src["port"] = pid
            rec["sources"].append({"kind": "intake", "via": src["via"], "joins": "start", "at": [r3(x_a), r3(yl), r3(zl)], "port": pid})
            x0 = x_b
        # the lane / header: start .. end, with its nodes
        lane_pts = [[x0, yl, zl], [x_end, yl, zl]]
        if fl:
            lane_pts, sp_ = gate(lane_pts)
            gates += [{"pipe": lane_id, "x0": r3(a), "x1": r3(b)} for a, b in sp_]
            pipe(lane_id, "header", it, L_["rate"], lane_pts, st, **{"to": {"tag": manifold[-1][0]["tag"], "port": manifold[-1][3]}})
        else:
            belt(lane_id, "lane-in", it, L_["rate"], lane_pts, st)
        # sources other than the edge intake
        for k, src in enumerate(L_["sources"]):
            if src["joins"] == "start-edge":
                continue
            xs_ = src["slot"]["x"]
            if src["kind"] == "intake":
                # a feeder from the intake edge along its own track to the join slot, then across to the lane
                tf = src["iv"]["track"]
                pid = f"P-IN-{short(it)}" + (f"-{len([p for p in ports if p['item'] == it]) + 1}" if any(p["item"] == it and p["dir"] == "in" for p in ports) else "")
                fid = f"{lane_id}-F{k}"
                if fl:
                    yf = ysp_(tf)
                    hop = occupied("SP", xs_, min(t, tf), max(t, tf), skip={L_["lane"]["key"], src["iv"]["key"]})
                    pts, sp_ = gate([[x_in_edge, yf, PZ], [xs_, yf, PZ]] + ns_pipe(xs_, yf, yl, hop)[1:])
                    gates += [{"pipe": fid, "x0": r3(a), "x1": r3(b)} for a, b in sp_]
                    pipe(fid, "feeder", it, src["rate"], pts, st, **{"from": {"port": pid}, "to": {"pipe": lane_id, "at": [r3(xs_), r3(yl), PZ]}})
                    FL.junction(f, r3(xs_), r3(yl), PZ, ctx.pipe(L_["rate"])["tier"], [lane_id, fid], stream=st, lane=lane_id)
                    # valve: a make-up that could give more than the line's net need (extractors clocked above it) would
                    # crowd out the by-product recycle; a valve on the feeder limits it to the need
                    w = src.get("water")
                    if src["via"] == "water":
                        wr = gd["buildings"][FL.WATER_X]["extractionRatePerMin"]
                        k0 = (w or {}).get("extractors") or FL.extractor_count(gd, src["rate"])
                        cap = k0 * wr * float((w or {}).get("clock") or src["rate"] / (k0 * wr))
                        if cap > src["rate"] + 1e-6:
                            xv = (x_in_edge + xs_) / 2
                            if any(a - 1.0 <= xv <= b + 1.0 for a, b in sp_):
                                xv = x_in_edge + sgn * 1.0      # on the feeder's ground run in the intake zone, off its gates
                            FL.valve(f, r3(xv), r3(yf), PZ, fid, src["rate"],
                                     f"limit the make-up to the net need ({src['rate']:g} m3/min): the extractors could give {cap:g}", ctx.pipe(src["rate"])["tier"], stream=st)
                else:
                    yf = ysb_(tf)
                    zf = zt(tf)
                    belt(fid, "feeder", it, src["rate"], [[x_in_edge, yf, zf], [xs_, yf, zf], [xs_, yf, zl], [xs_, yl, zl]], st, link=(src.get("link") or {}).get("id"))
                    node("merger", xs_, yl, zl, lane_id, st, feeder=fid)
                ports.append({"id": pid, "dir": "in", "item": it, "rate": r3(src["rate"]), "mode": src.get("mode") or ("pipe" if fl else "belt"),
                              "x": r3(x_in_edge), "y": r3(yf), "z": r3(PZ if fl else zt(tf)), "link": (src.get("link") or {}).get("id"), "via": src["via"],
                              **({"node": src["node"]["id"]} if src["via"] == "node" else {})})
                src["port"] = pid
                rec["sources"].append({"kind": "intake", "via": src["via"], "joins": "junction" if fl else "merger", "at": [r3(xs_), r3(yl), r3(zl)], "port": pid, "pipe" if fl else "belt": fid})
                continue
            # a producer cell or the input dock: collector on the north band, channel down the slot to the lane
            tn = src["iv"]["track"]
            ps = ports_of(src["elem"], it, roleO)
            ps.sort(key=lambda c: -abs(c[1]["x"] - xs_))          # farthest from the slot first: the collector's start
            cid = f"{'HC' if fl else 'CL'}-{short(it)}-{k}"
            chid = f"{'HCH' if fl else 'CH'}-{short(it)}-{k}"
            q = r3(sum(c[2] for c in ps))
            if fl:
                yn = ynp_(tn)
                pipe(cid, "collector", it, q, [[ps[0][1]["x"], yn, PZ], [xs_, yn, PZ]], st, **{"to": {"pipe": chid}})
                for j, (m, p, rate, pk) in enumerate(ps):
                    hop = occupied("NP", p["x"], -1, tn, skip={src["iv"]["key"]})
                    pts = [[p["face"][0], p["face"][1], p["z"]], [p["x"], p["y"], p["z"]]] + (ns_pipe(p["x"], p["y"], yn, hop) if abs(p["z"] - PZ) < 1e-6 else [[p["x"], p["y"], PZ], [p["x"], yn, PZ]])
                    if j:
                        FL.junction(f, r3(p["x"]), r3(yn), PZ, ctx.pipe(q)["tier"], [cid, f"{cid}-{m['tag']}"], stream=st, lane=cid)
                    pipe(f"{cid}-{m['tag']}", "lane-out", it, rate, pts, st, **{"from": {"tag": m["tag"], "port": pk}, "to": {"pipe": cid}})
                hop = occupied("NP", xs_, -1, tn, skip={src["iv"]["key"]}) + occupied("SP", xs_, -1, t, skip={L_["lane"]["key"]})
                pipe(chid, "channel", it, q, ns_pipe(xs_, yn, yl, hop), st, **{"from": {"pipe": cid}, "to": {"pipe": lane_id}})
                if src["joins"] != "start":
                    FL.junction(f, r3(xs_), r3(yl), PZ, ctx.pipe(L_["rate"])["tier"], [lane_id, chid], stream=st, lane=lane_id)
            else:
                yn, zn = ynb_(tn), zt(tn)
                belt(cid, "lane-out", it, q, [[ps[0][1]["x"], yn, zn], [xs_, yn, zn]], st)
                for j, (m, p, rate, pk) in enumerate(ps):
                    lift("rise", p["x"], p["y"], LY.PORT_Z, zn, rate, m["tag"], pk, it)
                    belt(f"{cid}-{m['tag']}", "connector", it, rate, [[p["x"], p["y"], zn], [p["x"], yn, zn]], st)
                    if j:
                        node("merger", p["x"], yn, zn, cid, st, machine=m["tag"], port=pk)
                belt(chid, "channel", it, q, [[xs_, yn, zn], [xs_, y_mid, zn], [xs_, y_mid, zl], [xs_, yl, zl]], st)
                if src["joins"] != "start":
                    node("merger", xs_, yl, zl, lane_id, st, feeder=chid)
            rec["sources"].append({"kind": src["kind"], "from": [m["tag"] for m, _, _, _ in ps], "joins": src["joins"], "at": [r3(xs_), r3(yl), r3(zl)],
                                   "pipe" if fl else "belt": chid, "collector": cid, "rate": q})
        # overflow (machines first): a Smart Splitter after the joins, its overflow branch to the dock storage
        if L_["overflow"] and not fl:
            xo = L_["smartSlot"]["x"]
            node("splitter", xo, yl, zl, lane_id, st, **({"class": SMART, "rule": "overflow", "smart": ["any", "overflow", "overflow"], "note": "centre to the manifold, overflow output to the dock"} if smart else {}))
            to_ = L_["ovf"]["track"]
            yo, zo = ysb_(to_), zt(to_)
            if abs(yo - yl) < 2.5:
                yo = yl + math.copysign(2.5, yo - yl)
            oid = f"{lane_id}-OVF"
            xe = dockp[-1][1]["x"]
            belt(oid, "lane-in", it, L_["rate"], [[xo, yl, zl], [xo, yo, zl], [xo, yo, zo], [xe, yo, zo]], st, overflow=True)
            dock_lane, dock_y, dock_z = oid, yo, zo
            rec["overflow"] = {"splitter": [r3(xo), r3(yl), r3(zl)], "smart": smart, "belt": oid}
        else:
            dock_lane, dock_y, dock_z = lane_id, yl, zl
        # consumer ports: splitters / junctions and drops
        for j, (m, p, rate, pk) in enumerate(manifold):
            last = j == len(manifold) - 1
            if fl:
                hop = occupied("SP", p["x"], -1, t, skip={L_["lane"]["key"]})
                pts = ns_pipe(p["x"], yl, p["y"], hop) + [[p["face"][0], p["face"][1], p["z"]]]
                if not last:
                    FL.junction(f, r3(p["x"]), r3(yl), PZ, ctx.pipe(L_["rate"])["tier"], [lane_id, f"{lane_id}-{m['tag']}"], stream=st, lane=lane_id)
                pipe(f"{lane_id}-{m['tag']}", "lane-in", it, rate, pts, st, **{"from": {"pipe": lane_id}, "to": {"tag": m["tag"], "port": pk}})
            else:
                node("splitter" if not last else "end", p["x"], yl, zl, lane_id, st, machine=m["tag"], port=pk)
                belt(f"{lane_id}-{m['tag']}", "connector", it, rate, [[p["x"], yl, zl], [p["x"], p["y"], zl]], st)
                lift("drop", p["x"], p["y"], LY.PORT_Z, zl, rate, m["tag"], pk, it)
            (rec["dock"] if m.get("blockDock") else rec["consumers"]).append({"tag": m["tag"], "port": pk, "rate": rate, "at": [r3(p["x"]), r3(yl), r3(zl)]})
        if L_["overflow"] and not fl:
            for j, (m, p, rate, pk) in enumerate(dockp):
                last = j == len(dockp) - 1
                node("splitter" if not last else "end", p["x"], dock_y, dock_z, dock_lane, st, machine=m["tag"], port=pk)
                belt(f"{dock_lane}-{m['tag']}", "connector", it, rate, [[p["x"], dock_y, dock_z], [p["x"], p["y"], dock_z]], st)
                lift("drop", p["x"], p["y"], LY.PORT_Z, dock_z, max(rate, 1e-3), m["tag"], pk, it)
                rec["dock"].append({"tag": m["tag"], "port": pk, "rate": rate, "at": [r3(p["x"]), r3(dock_y), r3(dock_z)], "overflow": True})
        # dispatch from the dock storage to the dock-end edge (links out of the site)
        if L_.get("disp"):
            tdp = L_["disp"]["track"]
            yd, zd = ynb_(tdp), zt(tdp)
            ms = [mm for d in L_["dock"] for mm in elems[d["elem"]]["machines"] if mm["item"] == it]
            ms.sort(key=lambda mm: -abs(mm["x"] - x_dock_edge))
            did = f"DS-{short(it)}"
            for l in L_["dispatch"]:
                rate = next(x["rate"] for x in l["items"] if x["item"] == it)
                belt(did, "dispatch", it, rate, [[ms[0]["out"][0]["x"], yd, zd], [x_dock_edge, yd, zd]], st, link=l["id"])
                ports.append({"id": f"P-OUT-{short(it)}", "dir": "out", "item": it, "rate": r3(rate), "mode": l["mode"], "x": r3(x_dock_edge), "y": r3(yd), "z": r3(zd), "link": l["id"]})
                if l["mode"] != "belt":
                    issues.append(f"dock: {l['id']} is {l['mode']}; the {l['mode']} station stands outside the block at P-OUT-{short(it)} (placed by hand)")
                break
            each = rate / len(ms)
            for j, mm in enumerate(ms):      # the dock storage gives the dispatched rate through its output (io.out)
                p = mm["out"][0]
                mm["io"]["out"] = [{"item": it, "rate": r3(each)}]
                lift("rise", p["x"], p["y"], LY.PORT_Z, zd, each, mm["tag"], 0, it)
                belt(f"{did}-{mm['tag']}", "connector", it, each, [[p["x"], p["y"], zd], [p["x"], yd, zd]], st)
                if j:
                    node("merger", p["x"], yd, zd, did, st, machine=mm["tag"], port=0)
            for d in L_["dock"]:
                d["unit"]["dispatch"] = r3(d["unit"].get("dispatch", 0.0) + rate * sum(1 for mm in ms if mm["tag"] in d["unit"].get("tags", [])) / len(ms))
            rec["dispatch"] = [l["id"] for l in L_["dispatch"]]
        rec_lines.append(rec)

    # ---- docks: records and ports
    storage, sinks = [], []
    for e in elems:
        if e["kind"] not in ("dock-in", "dock-out"):
            continue
        for u in e["units"]:
            b = B[u["cls"]]
            tag_ = u["tags"][0] if len(u["tags"]) == 1 else f"{u['tags'][0]}..{u['tags'][-1][-3:]}"
            if u["cls"] == "Build_ResourceSink_C":   # an outlet, not storage: no buffer (the sink takes all it gets)
                sinks.append({"tag": tag_, "item": u["item"], "class": u["cls"], "inRate": r3(u["rate"]), "port": f"P-DOCK-{short(u['item'])}",
                              "note": "AWESOME Sink at the output dock: the by-product is sunk for points"})
                ports.append({"id": f"P-DOCK-{short(u['item'])}", "dir": "out", "item": u["item"], "rate": r3(u["rate"]), "mode": "sink",
                              "x": r3(u["xs"][0]), "y": r3(W), "z": 0.0, "link": None, "kind": u["kind"]})
                continue
            rin = r3(u["rate"]) if e["kind"] == "dock-out" else 0.0
            rout = r3(u["rate"]) if e["kind"] == "dock-in" else r3(u.get("dispatch", 0.0))
            flow = max(rin, rout)
            entry = {"tag": tag_, "item": u["item"], "dock": "input" if e["kind"] == "dock-in" else "output",
                     "kind": u.get("kind", "external"), "containers": u["count"], "class": u["cls"], "capacityItems": u.get("capacity"),
                     "inRate": rin, "outRate": rout,
                     "bufferMin": round(u["capacity"] / flow, 1) if u.get("capacity") and flow > 1e-9 else None}
            if e["kind"] == "dock-in":
                entry.update(stock=u["stock"], note=u.get("note"))
                ports.append({"id": f"P-DOCK-{short(u['item'])}", "dir": "in", "item": u["item"], "rate": r3(u["rate"]), "mode": "hand", "x": r3(u["xs"][0]), "y": 0.0, "z": 0.0,
                              "link": None, "note": u.get("note") or "external input: filled from outside the plan"})
            else:
                ports.append({"id": f"P-DOCK-{short(u['item'])}", "dir": "out", "item": u["item"], "rate": r3(u["rate"]), "mode": "dock",
                              "x": r3(u["xs"][0]), "y": r3(W), "z": 0.0, "link": None, "kind": u["kind"]})
            storage.append(entry)
    # ---- own nodes: hand-placed miners on the node, turned so their output faces the slab, and a hand-routed handoff
    # that rises at the miner's lift and meets the intake port at the slab edge
    origin = None
    want = (-1, 0) if intake_east else (1, 0)
    if local_nodes and site.get("x") is not None:
        nx_ = sum(n["x"] for n in local_nodes) / len(local_nodes)
        ny_ = sum(n["y"] for n in local_nodes) / len(local_nodes)
        clear = max(B[n.get("minerClass") or tl["miner"]["class"]]["l"] / 2 + 2.5 for n in local_nodes)   # miner half + lift + 1 m
        wx = (nx_ - clear - L) if intake_east else (nx_ + clear)
        wy = site["y"] + W / 2
        wy = min(max(wy, ny_ + 2.0), ny_ + W - 2.0)            # the node stays beside the slab, within its y range
        origin = {"worldX": round(wx, 2), "worldY": round(wy, 2), "anchored": True,
                  "note": "node-anchored block: the intake end sits beside its own nodes; local x = world x - worldX, local y = worldY - world y"}
    else:
        origin = {"worldX": round(site.get("x", L / 2) - L / 2, 2), "worldY": round(site.get("y", -W / 2) + W / 2, 2),
                  "note": "site point = slab centre; local x = world x - worldX, local y = worldY - world y"}
    loc = lambda wx_, wy_: (wx_ - origin["worldX"], origin["worldY"] - wy_)
    hand = []
    hand_poles = []
    for k, n in enumerate(local_nodes):
        mcls = n.get("minerClass") or tl["miner"]["class"]
        lx, ly = loc(n["x"], n["y"])
        m = FA.mk(f"MN-{101 + k}", mcls, lx, ly, yaw_to(mcls, "belt", "out", want), handPlaced=True, reason="Miners cannot be in blueprints: place on the node",
                  node=n["id"], item=n["item"], purity=n["purity"], clock=n["clock"], rate=n["rate"], tier=n.get("miner"),
                  powerMW=round((gd["buildings"][mcls].get("powerConsumption") or 5) * n["clock"] ** 1.321928, 3), worldZ=n["z"])
        m["io"] = {"in": [], "pipeIn": [], "out": [{"item": n["item"], "rate": n["rate"]}], "pipeOut": []}
        f["machines"].append(m); hand.append(m)
        p = next((pp for pp in ports if pp.get("node") == n["id"]), None)
        po = m["out"][0]
        if p:
            pts = [[po["face"][0], po["face"][1], LY.PORT_Z], [po["x"], po["y"], LY.PORT_Z], [po["x"], po["y"], p["z"]], [po["x"], p["y"], p["z"]], [p["x"], p["y"], p["z"]]]
            belt(f"HO-{m['tag']}", "handoff", n["item"], n["rate"], pts, f"S-{short(n['item'])}", handRouted=True,
                 note="hand-routed from the miner (terrain): a lift at the miner's output, then to the intake port at the slab edge", to={"port": p["id"]})
        side = 1.0 if intake_east else -1.0
        hand_poles.append((f"MN-P{k + 1:02d}", m["x"] + side * (max(m["w"], m["l"]) / 2 + 1.5), m["y"], m["tag"]))
    # ---- water: hand-placed extractors at factory.water.at (fluid.py), turned toward the block, with a hand-routed main
    # to the intake port (several extractors: short mains join the farthest one's, the trunk, at hand-placed junctions).
    # The main's column beside the slab edge keeps 1 m from the hand-routed runs already there (the miners' handoffs and
    # their lifts). Pumps (fluid.pump_chain) stand on the main's climb when the rise from the extractor connector to the
    # network's highest point is over the 10 m source head: the first within that head (at the foot of the climb when it
    # can be), each further one within the head of the pump below it; hand-placed on the main, with hand-placed poles.
    wrec = None
    for it, L_ in lines.items():
        for src in L_["sources"]:
            if src.get("via") != "water":
                continue
            p = next(pp for pp in ports if pp["id"] == src.get("port"))
            w = src.get("water")
            q = src["rate"]
            k_ = (w or {}).get("extractors") or FL.extractor_count(gd, q)
            if w and w.get("at"):
                ax, ay = loc(w["at"][0], w["at"][1])
                dzw = (w["at"][2] if len(w["at"]) > 2 else site.get("z", 0)) - site.get("z", 0)
            else:
                ax, ay = ((L + 16.0) if intake_east else -16.0), W / 2
                dzw = 0.0
                issues.append("assumption: open water within reach of the intake end (the master plan has no water.at: extractors placed "
                              "16 m beyond it by hand); confirm on the map")
            dx_, dy_ = p["x"] - ax, p["y"] - ay
            wyaw = yaw_to(FL.WATER_X, "pipe", "out", (0, 1 if dy_ > 0 else -1) if abs(dy_) >= abs(dx_) else (1 if dx_ > 0 else -1, 0))
            step = (22.0 if ax >= p["x"] else -22.0) if abs(dy_) >= abs(dx_) else 0.0
            place = (lambda j: (ax + step * j, ay)) if step else (lambda j: (ax, ay + 22.0 * j))
            hr = [(c, d) for rr in f["belts"] + f["pipes"] if rr.get("handRouted") for c, d in zip(rr["points"], rr["points"][1:])]
            out_ = 1.0 if intake_east else -1.0
            n_m, n_p, n_n = len(f["machines"]), len(f["pipes"]), len(f["fluidNodes"])

            def lay_water(mx):
                """The extractors and their mains with the column at mx; returns (extractors, clearance to the hand-routed runs).
                Several extractors stand in a row, their bends in a line: the farthest one's main is the trunk, along that line
                through every other bend (a hand-placed Cross junction where each short main joins it), then to the column."""
                del f["machines"][n_m:], f["pipes"][n_p:], f["fluidNodes"][n_n:]
                last = lambda j, po: [[mx, po["y"], PZ], [mx, p["y"], PZ], [p["x"], p["y"], PZ]]
                ex = FL.hand_extractors(f, ctx, FA.mk, q, k_, place, (last if k_ == 1 else (lambda j, po: [])), p["id"], yaw=wyaw)
                for e_ in ex:     # the extractor stands on the water: its base and connector are dzw below (above) the slab
                    e_["z"] = r3(dzw)
                    e_["worldZ"] = round(site.get("z", 0) + dzw, 2)
                    for pt in e_["pipeOut"]:
                        pt["z"] = r3(pt["z"] + dzw)
                    e_["io"] = {"in": [], "pipeIn": [], "out": [], "pipeOut": [{"item": "Water", "rate": r3(q / k_)}]}
                    mp_ = next(pp for pp in f["pipes"] if pp["id"] == f"WATER-MAIN-{e_['tag']}")
                    for pt in mp_["points"][:2]:
                        pt[2] = r3(pt[2] + dzw)
                    mp_["stream"] = "S-WATER"
                    if k_ == 1:
                        mp_["to"] = {"port": p["id"]}
                if k_ > 1:
                    bends = [[e_["pipeOut"][0]["x"], e_["pipeOut"][0]["y"], e_["pipeOut"][0]["z"]] for e_ in ex]
                    trunk = next(pp for pp in f["pipes"] if pp["id"] == f"WATER-MAIN-{ex[-1]['tag']}")
                    trunk["points"] = trunk["points"][:2] + [list(map(r3, b_)) for b_ in bends[-2::-1]] + [list(map(r3, v)) for v in last(0, ex[0]["pipeOut"][0])]
                    trunk.update(rate=r3(q), tier=ctx.pipe(q)["tier"], to={"port": p["id"]}, trunk=True)
                    for j, e_ in enumerate(ex[:-1]):
                        mp_ = next(pp for pp in f["pipes"] if pp["id"] == f"WATER-MAIN-{e_['tag']}")
                        mp_["to"] = {"pipe": trunk["id"], "at": list(map(r3, bends[j]))}
                        f["fluidNodes"].append({"id": f"WX-JOIN-{j + 1}", "kind": "junction", "class": FL.CROSS, "x": r3(bends[j][0]), "y": r3(bends[j][1]), "z": r3(bends[j][2]),
                                                "yaw": 0, "tier": trunk["tier"], "handPlaced": True, "pipes": [trunk["id"], mp_["id"]],
                                                "note": f"{e_['tag']}'s main joins the trunk from {ex[-1]['tag']} (on the terrain, by hand)"})
                mine = [c for pp in f["pipes"][n_p:] for c in zip(pp["points"], pp["points"][1:])]
                return ex, min([_seg_dist(c0, c1, e0, e1)[0] for c0, c1 in mine for e0, e1 in hr] + [99.0])
            tried = []
            for d_ in (1.5, 0.5, 3.0, 4.5, 6.0):     # the column: 1.5 m out of the slab, else on its edge, else further out
                ex, gap_ = lay_water(x_in_edge + out_ * d_)
                tried.append((gap_, -len(tried), d_))
                if gap_ >= 1.0 - 1e-6:
                    break
            else:                                     # none keeps 1 m: the one with the most room (G2 warns on it)
                ex, gap_ = lay_water(x_in_edge + out_ * max(tried)[2])
            mx = x_in_edge + out_ * (d_ if gap_ >= 1.0 - 1e-6 else max(tried)[2])
            mains = [f"WATER-MAIN-{e_['tag']}" for e_ in ex]
            zc = ex[0]["pipeOut"][0]["z"]
            ztop = max(pt[2] for pp in f["pipes"] if pp.get("fluid") == "Water" for pt in pp["points"])
            rise = max(0.0, ztop - zc)
            pms = []
            for e_ in ex[-1:]:     # a pump chain on the climb of the main to the port (the trunk when several join it)
                mp_ = next(pp for pp in f["pipes"] if pp["id"] == f"WATER-MAIN-{e_['tag']}")
                zc_ = e_["pipeOut"][0]["z"]
                chain = FL.pump_chain(tl["pumps"], ztop - zc_, cap=max(pt[2] for pt in mp_["points"]) - zc_)
                if chain is None:
                    issues.append(f"tier: a {ztop - zc_:.1f} m rise needs a pump and none is unlocked")
                    continue
                for pm in FL.place_pumps(ctx, mp_["points"], zc_, chain, mp_["id"], start=101 + len(pms), handPlaced=True):
                    pm["worldZ"] = round(site.get("z", 0) + pm["z"], 2)
                    pm["note"] = (f"place by hand on {mp_['id']} where it is {pm['aboveSourceM']:g} m above the extractor's connector (world z {pm['worldZ']:g}): "
                                  f"pump {pm['chain'][0]} of {pm['chain'][1]}, within the head below it; the main follows the terrain")
                    pms.append(pm)
            f["fluidNodes"].extend(pms)
            hand += ex
            for j, e_ in enumerate(ex):
                hand_poles.append((f"WX-P{j + 1:02d}", e_["x"] + e_["w"] / 2 + 1.5, e_["y"], e_["tag"]))
            for j, pm in enumerate(pms):
                hand_poles.append((f"PU-P{j + 1:02d}", pm["x"] + 1.5, pm["y"], pm["id"]))
            wrec = {"perMin": q, "extractors": k_, "clock": ex[0]["clock"], "at": (w or {}).get("at"), "riseM": round(rise, 2),
                    "pump": pms[0]["tier"] if pms else None, "pumps": len(pms), "pumpIds": [pm["id"] for pm in pms],
                    "pipeTier": ctx.pipe(q)["tier"], "confirmed": bool((w or {}).get("confirmed")), "port": p["id"], "mains": mains,
                    "trunk": mains[-1], "columnX": r3(mx)}
            if w and w.get("at") and not w.get("confirmed"):
                issues.append(f"assumption: water at ({w['at'][0]:g}, {w['at'][1]:g}) and its height are not confirmed in the game (extractors hand-placed)")
    # ---- power: a head pole for the grid tie-in (P-IN-POWER) at the end nearer the tie-in, Mk1 poles on the north strip
    # (two powered machines each) chained from it, an auxiliary pole beside the head for the lines strung on (to the
    # outposts this block feeds) and the hand-placed poles out to the miners and extractors (Mk1: 4 connections each)
    tie = site.get("tieIn") or None
    if tie:
        head_x = 1.5 if (tie[0] - origin["worldX"]) < L / 2 else L - 1.5
    else:
        head_x = (L - 1.5) if intake_east else 1.5
    inward = 1.0 if head_x < L / 2 else -1.0
    yp = W - 1.0
    powered = sorted([m for m in all_m if (m.get("powerMW") or 0) > 0], key=lambda m: abs(m["x"] - head_x))
    pts, attach = [], []
    for k in range(0, len(powered), 2):
        pair = powered[k:k + 2]
        px = sum(m["x"] for m in pair) / len(pair)
        pts.append((FA.clear_of_edges(px, 0.0, S, 1.0) if abs(px - round(px / S) * S) < 1.0 else px, yp))
        attach.append([m["tag"] for m in pair])
    plinks = (meta_mp or {}).get("powerLinks", [])
    out_power = [l for l in plinks if l["from"] == sid]
    f["power"]["poles"].append({"id": "BK-GRID", "x": r3(head_x), "y": r3(yp), "z": 0.0, "import": True,
                                "note": "head pole: the power line from the grid tie-in ends here (P-IN-POWER)"})
    ids = FA.poles_chain(f, pts, "BK-P", attach) if pts else []
    if ids:
        f["power"]["lines"].append(["BK-GRID", ids[0]])
    ext = {"BK-GRID": 1}                     # connections made by hand outside the model (the tie-in line, lines strung on)
    hang = "BK-GRID"
    if out_power or hand_poles:
        f["power"]["poles"].append({"id": "BK-AUX", "x": r3(head_x + inward * 3.0), "y": r3(yp - 2.0), "z": 0.0,
                                    "note": "auxiliary pole: the lines strung on to the outposts and the hand-placed poles start here"})
        f["power"]["lines"].append(["BK-GRID", "BK-AUX"])
        ext["BK-AUX"] = len(out_power)
        hang = "BK-AUX"
    deg = defaultdict(int)
    for a_, b_ in f["power"]["lines"]:
        deg[a_] += 1; deg[b_] += 1
    for k_, v_ in ext.items():
        deg[k_] += v_
    poles_ = {p_["id"]: p_ for p_ in f["power"]["poles"]}
    prev = hang
    for pid, x, y, tag in hand_poles:     # a chain from the auxiliary pole: pole -> its building, pole -> next pole
        if deg[prev] >= 4:
            prev = min((q_ for q_ in poles_ if deg[q_] < 4), key=lambda q_: math.hypot(poles_[q_]["x"] - x, poles_[q_]["y"] - y))
        f["power"]["poles"].append({"id": pid, "x": r3(x), "y": r3(y), "z": 0.0, "handPlaced": True})
        f["power"]["lines"].append([prev, pid]); f["power"]["lines"].append([pid, tag])
        deg[prev] += 1; deg[pid] += 2
        poles_[pid] = f["power"]["poles"][-1]
        prev = pid
    if deg[hang] > 4:
        issues.append(f"power: {hang} needs {deg[hang]} connections (Mk1: 4): add a pole beside it for the lines strung on")
    pumps_mw = sum(n.get("powerMW", 0) for n in f["fluidNodes"] if n.get("kind") == "pump")
    consumed = round(sum(m.get("powerMW", 0) for m in f["machines"]) + pumps_mw, 1)
    f["powerMW"] = consumed
    ports.append({"id": "P-IN-POWER", "dir": "in", "item": None, "rate": consumed, "mode": "power", "x": r3(head_x), "y": r3(yp), "z": 0.0,
                  "link": next((l["id"] for l in plinks if l["to"] == sid), None), **({"tieIn": tie} if tie else {}),
                  "note": "MW drawn from the grid: machines, miners, extractors, pumps"})
    for k, l in enumerate(out_power):
        ports.append({"id": f"P-OUT-POWER-{k + 1}", "dir": "out", "item": None, "rate": float(((meta_mp or {}).get("demandMW") or {}).get(l["to"], 0.0)), "mode": "power", "x": r3(head_x + inward * 3.0), "y": r3(yp - 2.0), "z": 0.0,
                      "link": l["id"], "to": l["to"], "note": "power line strung by hand from the auxiliary pole"})
    # ---- signs (only with the Label Sign Bundle in the basis: an AWESOME shop item) and zones
    for e in elems:
        if e["kind"] == "cell":
            s = e["step"]
            tags = [m["tag"] for m in e["machines"]]
            m0 = e["machines"][0]
            if techlevel.signs_ok(tl):
                f["signs"].append({"x": r3(min(m["x"] for m in e["machines"]) - m0["w"] / 2 + 0.5), "y": r3(y_in - 0.5), "z": 3.0, "yaw": 180,
                                   "text": tags[0] if len(tags) == 1 else f"{tags[0]}..{tags[-1][-3:]}", "label": f"{s['item'].upper()} {round(s['ratePerMin'])}/MIN"})
            f["zones"].append({"kind": "process", "label": f"{s['item']} | {len(tags)}x {s['machine']} @ {s['clock'] * 100:.1f}%", "x0": r3(e["x0"]), "x1": r3(e["x1"]),
                               "y0": r3(y_in), "y1": r3(y_in + lmax), "row": 1})
        else:
            f["zones"].append({"kind": "dock", "label": ("Input dock: " if e["kind"] == "dock-in" else "Output dock: ") + ", ".join(f"{u['item']} {u['count']}x {B[u['cls']]['name']}" for u in e["units"]),
                               "x0": r3(e["x0"]), "x1": r3(e["x1"]), "y0": r3(y_in), "y1": r3(y_in + lmax), "row": 1})
    g0 = gap_span.get(0)
    if g0:
        f["zones"].append({"kind": "intake", "label": "Intake end: " + ", ".join(sorted(intake)), "x0": r3(g0[0]), "x1": r3(g0[1]), "y0": 0.0, "y1": r3(W), "row": 0})

    # ---- finish
    facility = {"ports": ports, "power": {"producedMW": 0.0, "consumedMW": consumed, "exportMW": -consumed}, "storage": storage,
                **({"sinks": sinks} if sinks else {}),
                "handPlaced": [{"tag": m["tag"], "class": m["class"], "reason": m["reason"], **({"node": m["node"]} if m.get("node") else {})}
                               for m in f["machines"] if m.get("handPlaced")]
                + [{"tag": n["id"], "class": n["class"], "reason": n["note"]} for n in f["fluidNodes"] if n.get("kind") == "pump" and n.get("handPlaced")],
                "origin": origin,
                "docks": {"input": [s_ for s_ in storage if s_["dock"] == "input"], "output": [s_ for s_ in storage if s_["dock"] == "output"]},
                "block": {"intakeEnd": "east" if intake_east else "west", "travel": "west" if intake_east else "east", "rowSouthFaceY": r3(y_in),
                          "tracks": {k: v for k, v in ntr.items()}, "aisles": [{"x0": a, "x1": b} for a, b in aisles], "gates": gates,
                          "cells": [{"element": k, "kind": e["kind"], "step": (e.get("step") or {}).get("item"), "recipe": (e.get("step") or {}).get("recipeClass"),
                                     "machines": [m["tag"] for m in e["machines"]], "x0": r3(e["x0"]), "x1": r3(e["x1"])} for k, e in enumerate(elems)],
                          "lines": rec_lines}}
    if wrec:
        facility["water"] = wrec
    fsite = {"id": sid, "x": site.get("x", origin["worldX"] + L / 2), "y": site.get("y", origin["worldY"] - W / 2), "z": site.get("z", 0.0), "biome": site.get("biome")}
    ttl = title or f"{sid} process block: {plan['target']} {plan['ratePerMin']:g}/min" + (f" (+ {', '.join(p['item'] for p in plan.get('products', [])[1:])})" if len(plan.get("products", [])) > 1 else "")
    # ---- shell (docs/17): walls on the slab edges with the hall facade, a foundation roof; panels stay open where belts,
    # pipes, machines or ports meet the wall. Doors at both ends of the travel line and at every aisle on the long sides.
    # "shell": false on the factory keeps an open-air pad.
    shell = (site or {}).get("shell", True)
    if shell:
        end = "W" if f["door"]["x"] < L / 2 else "E"
        doors = [(end, f["door"]["y"]), ("E" if end == "W" else "W", f["door"]["y"])] + [(sd, (a + b) / 2) for a, b in aisles for sd in ("S", "N")]
        S_ = FA.DES.get(designer or "Mk1", 32.0)
        roof = LY.roof_steps(f, L, S_)    # a stepped roofline: lower over the docks and small machines
        f["walls"] = LY.shell_walls(dict(f, ports=ports), L, W, S_, doors, heights=roof)
        f["roof"] = roof
        f["frame"] = LY.frame_beams(f, L, W, S_, roof)                      # pilasters, plinth and cornice beams
        if (site or {}).get("lights", True):
            f["lights"] = LY.light_grid(dict(f, ports=ports), L, W, S_, roof)
    f["frame"] = f.get("frame", []) + LY.rack_beams(dict(f, ports=ports), W, FA.DES.get(designer or "Mk1", 32.0))   # racks under the overhead tracks
    if techlevel.signs_ok(tl):   # a sign inside the wall at every belt and pipe port, facing in (sign yaw: faces yaw - 90)
        for pt in ports:
            if pt.get("mode") == "power":
                continue
            edge = min((("W", pt["x"]), ("E", L - pt["x"]), ("S", pt["y"]), ("N", W - pt["y"])), key=lambda e: e[1])[0]
            dx, dy, yaw = {"W": (1.0, 0, 90), "E": (-1.0, 0, 270), "S": (0, 1.0, 180), "N": (0, -1.0, 0)}[edge]
            f["signs"].append({"x": r3(min(L - 0.5, max(0.5, pt["x"] + dx))), "y": r3(min(W - 0.5, max(0.5, pt["y"] + dy))), "z": 3.0, "yaw": yaw,
                               "text": f"{'IN' if pt['dir'] == 'in' else 'OUT'} {(pt.get('item') or '').upper()}"[:32], "label": f"{pt['id']} {pt.get('rate', 0):g}/MIN"})
    model = FA.finish(fsite, "block", ttl, L, W, f["height"], f, facility, ctx, designer, roof=(f["roof"] if shell else False), ground=True)
    model["meta"]["facility"]["origin"] = {k: origin[k] for k in ("worldX", "worldY")} | ({"anchored": True} if origin.get("anchored") else {})
    model["meta"]["target"], model["meta"]["ratePerMin"] = plan["target"], plan["ratePerMin"]
    model["meta"]["conventions"]["machineYaw"] = "inputs face south (-Y): buildings.json machines turned (Refinery yaw 180), hall machines yaw 0"
    model["meta"]["conventions"]["pipeZ"] = PZ
    model["meta"]["conventions"]["pipeHopZ"] = HOP
    model["steps"] = [dict(s_, floor="L1", tags=[m["tag"] for e in elems if e.get("step") is s_ for m in e["machines"]]) for s_ in plan["steps"]]
    model["raw"] = plan.get("raw", [])
    model["external"] = plan.get("external", [])
    model["products"] = plan.get("products", [])
    model["exports"] = plan.get("exports", [])
    model["streams"] = [{"id": r_["stream"], "item": r_["item"], "kind": "fluid" if r_["fluid"] else "internal", "rate": r_["rate"],
                         "tier": (ctx.pipe(r_["rate"]) or {}).get("tier") if r_["fluid"] else ctx.tier(min(r_["rate"], ctx.max_rate()))} for r_ in rec_lines]
    return model


# ---------------------------------------------------------------- G2 block checks
def _seg_dist(p, q, r, s):
    """Smallest distance between 3D segments pq and rs."""
    import numpy as np
    p, q, r, s = (np.array(v, dtype=float) for v in (p, q, r, s))
    d1, d2, w = q - p, s - r, p - r
    a, b, c, d, e = d1 @ d1, d1 @ d2, d2 @ d2, d1 @ w, d2 @ w
    den = a * c - b * b
    if a < 1e-12 and c < 1e-12:
        return float(np.linalg.norm(p - r)), p, r
    if a < 1e-12:
        sc, tc = 0.0, min(1.0, max(0.0, e / c))
    elif c < 1e-12:
        sc, tc = min(1.0, max(0.0, -d / a)), 0.0
    else:
        sc = min(1.0, max(0.0, (b * e - c * d) / den)) if den > 1e-12 else 0.0
        tc = (b * sc + e) / c
        if tc < 0:
            tc, sc = 0.0, min(1.0, max(0.0, -d / a))
        elif tc > 1:
            tc, sc = 1.0, min(1.0, max(0.0, (b - d) / a))
    cp, cq = p + sc * d1, r + tc * d2
    return float(np.linalg.norm(cp - cq)), cp, cq


def _key(p, nd=2):
    return tuple(round(v, nd) for v in p)


_on = FL.on_line                 # shared with fluid.py (facility power plants use the same network and head checks)
pipe_networks = FL.pipe_networks


def check(model, ctx, plan=None):
    """The block checks of G2 facility (on top of facility.check). Returns (fails, warnings)."""
    f = model["floors"][0]
    fails, warn = [], []
    tl = ctx.tl
    gd = ctx.gd
    steps = plan["steps"] if plan else model.get("steps", [])
    machines = f["machines"]
    by_tag = {m["tag"]: m for m in machines}
    belts = f["belts"]
    pipes = f["pipes"]
    pip = {p["id"]: p for p in pipes}
    # 1. every port the recipe uses is connected (belt: a lift at the port or a belt ending at its face; pipe: a pipe ending at its face)
    for m in machines:
        for role, kind in (("in", "belt"), ("out", "belt"), ("pipeIn", "pipe"), ("pipeOut", "pipe")):
            for k, io in enumerate((m.get("io") or {}).get(role, [])):
                p = m[role][k]
                if kind == "belt":
                    ok = any(lf.get("machine") == m["tag"] and lf.get("port") == k and math.dist((lf["x"], lf["y"]), (p["x"], p["y"])) < 0.05 for lf in f["lifts"]) or \
                         any(math.dist(e[:2], (p["x"], p["y"])) < 0.05 or math.dist(e[:2], p["face"]) < 0.05 for b in belts for e in (b["points"][0], b["points"][-1]))
                else:
                    ok = any(math.dist(e, (p["face"][0], p["face"][1], p["z"])) < 0.05 for q in pipes for e in (q["points"][0], q["points"][-1]))
                if not ok:
                    fails.append(f"{m['tag']} {kind} {'input' if role in ('in', 'pipeIn') else 'output'} {k} ({io['item']}) is not connected")
    # 2. pipe tiers in the basis and within capacity
    cap = {t["tier"]: t["rate"] for t in tl["pipes"]}
    for p in pipes:
        if p.get("tier") not in cap:
            fails.append(f"pipe {p['id']} is {p.get('tier')}, not in the basis ({', '.join(cap) or 'none'})")
        elif p["rate"] > cap[p["tier"]] + 1e-6:
            fails.append(f"pipe {p['id']} {p['rate']:g} m3/min over {p['tier']} ({cap[p['tier']]:g})")
    # 3. head: every pump stands on its pipe within the head below it (the source's 10 m, then the pump below it), and every
    # network's highest point is within the last head (fluid.head_check); the water record agrees with the pumps placed
    nets = pipe_networks(f)
    pumps = [n for n in f["fluidNodes"] if n.get("kind") == "pump"]
    fails += FL.head_check(f, nets)
    w = model["facility"].get("water")
    if w and w.get("riseM", 0) > FL.EXTRACTOR_HEAD and not w.get("pump"):
        fails.append(f"water main rises {w['riseM']:g} m with no pump")
    if w and w.get("pumps", 0) != len([n for n in pumps if set(n.get("pipes", [])) & set(w.get("mains", []))]):
        fails.append(f"water: {w.get('pumps', 0)} pumps in the water record, {len([n for n in pumps if set(n.get('pipes', [])) & set(w.get('mains', []))])} on the mains")
    # 4. Cross junctions take at most 4 pipes
    for n in f["fluidNodes"]:
        if n.get("kind") != "junction" or n.get("handPlaced"):
            continue
        J = (n["x"], n["y"], n["z"])
        c = 0
        for p in pipes:
            ends = (p["points"][0], p["points"][-1])
            if any(math.dist(J, e) < 0.05 for e in ends):
                c += 1
            elif _on(J, p["points"]):
                c += 2
        if c > FL.CROSS_MAX:
            fails.append(f"junction at ({n['x']:g}, {n['y']:g}) takes {c} pipes (Cross: {FL.CROSS_MAX})")
        if c < 3:
            warn.append(f"junction at ({n['x']:g}, {n['y']:g}) takes only {c} pipes")
    # 5. every pipe network balances: sources (machine outputs, extractors, intake ports) = consumers (machine inputs, buffers)
    ports = model["facility"].get("ports", [])
    for net in nets:
        endpoints = [e for pid in net for e in (pip[pid]["points"][0], pip[pid]["points"][-1])]
        near = lambda pt: any(math.dist(pt, e) < 0.05 for e in endpoints)
        src, use, items = 0.0, 0.0, set()
        has_x, xsrc = False, 0.0
        for m in machines:
            for role, sign in (("pipeOut", 1), ("pipeIn", -1)):
                for k, io in enumerate((m.get("io") or {}).get(role, [])):
                    p = m[role][k]
                    if near((p["face"][0], p["face"][1], p["z"])):
                        items.add(io["item"])
                        if m["class"] == FL.WATER_X:   # an extractor gives clock x its extraction rate
                            xsrc += m.get("clock", 1.0) * gd["buildings"][FL.WATER_X]["extractionRatePerMin"]
                            has_x = True
                        elif sign > 0:
                            src += io["rate"]
                        else:
                            use += io["rate"]
        valves = [n_["limit"] for n_ in f["fluidNodes"] if n_.get("kind") == "valve" and set(n_.get("pipes", [])) & net]
        src += min(xsrc, sum(valves)) if valves else xsrc     # a valve on the make-up passes at most its limit
        if not has_x:   # an intake port with no extractor behind it (standalone, or a pipe link) supplies its rate
            for p in ports:
                if p["dir"] == "in" and p.get("mode") in ("pipe",) and near((p["x"], p["y"], p["z"])):
                    src += p["rate"]; items.add(p["item"])
        if len(items) > 1:
            fails.append(f"pipe network {sorted(net)[0]}.. mixes {', '.join(sorted(items))}")
        if abs(src - use) > 0.01 * max(1.0, use) + 0.05:
            fails.append(f"pipe network {sorted(net)[0]}.. ({', '.join(sorted(items))}): sources {src:g} != consumers {use:g} m3/min")
    # 6. every by-product reused inside the plant: its producer's port and the consumer's port are on one line; every product
    # or by-product sent out (delivered, to a dock, stored or sunk) reaches its unit at the output dock (an AWESOME Sink for
    # 'sink')
    bnet = belt_networks(f)
    sink_tags = {m["tag"] for m in machines if m["class"] == "Build_ResourceSink_C"}
    for s in steps:
        for bp_ in s.get("byproducts", []):
            for t in bp_.get("to", []):
                if t.get("kind") != "step":
                    continue
                prod = [m for m in machines if m.get("step") == s["item"]]
                cons = [m for m in machines if m.get("step") == t["to"]]
                if not prod or not cons:
                    fails.append(f"loop {s['item']} -> {bp_['item']} -> {t['to']}: machines missing"); continue
                ok = _joined(f, bnet, nets, pip, prod[0], cons[0], bp_["item"], bp_.get("fluid"))
                if not ok:
                    fails.append(f"loop not closed: {bp_['item']} from {prod[0]['tag']} does not reach {cons[0]['tag']}")
        for pr in s.get("products") or []:
            for t in pr.get("to", []):
                if t.get("kind") not in ("deliver", "dock", "store", "sink"):
                    continue
                prod = [m for m in machines if m.get("step") == s["item"]]
                docks = [m for m in machines if m.get("blockDock") == "out" and m.get("item") == pr["item"]]
                if t["kind"] == "sink" and not any(m["tag"] in sink_tags for m in docks) and not any(f"{pr['item']} cannot go to an AWESOME Sink" in i for i in model.get("issues", [])):
                    fails.append(f"{pr['item']} goes to the sink but no AWESOME Sink at the output dock takes it")
                if not prod or not docks:
                    fails.append(f"{s['item']}: {pr['item']} {t['kind']} has no {'producer' if not prod else 'unit at the output dock'}"); continue
                if not any(_joined(f, bnet, nets, pip, prod[0], d, pr["item"], pr.get("fluid")) for d in docks):
                    fails.append(f"{pr['item']} from {prod[0]['tag']} does not reach the output dock ({', '.join(d['tag'] for d in docks)})")
    # 7. machine counts, recipes and clocks equal the plan
    for s in steps:
        ms = [m for m in machines if m.get("step") == s["item"]]
        if len(ms) != s["machines"]:
            fails.append(f"{s['item']}: {len(ms)} machines placed, plan {s['machines']}")
        bad = [m["tag"] for m in ms if m.get("recipe") != s["recipeClass"] or abs(m.get("clock", 1) - s["clock"]) > 1e-4]
        if bad:
            fails.append(f"{s['item']}: recipe or clock differs from the plan on {', '.join(bad)}")
    # 8. power = plan + miners + extractors + pumps (within 5 %)
    want = sum(s["powerMW"] for s in steps) + sum(m.get("powerMW", 0) for m in machines if m.get("handPlaced") and m["class"] != "Build_ResourceSink_C") + \
        sum(n.get("powerMW", 0) for n in pumps) + sum(m.get("powerMW", 0) for m in machines if m["class"] == "Build_ResourceSink_C")
    got = model["facility"]["power"]["consumedMW"]
    if abs(got - want) > 0.05 * max(1.0, want):
        fails.append(f"power {got:g} MW in the block vs {want:.1f} MW from the plan, miners, extractors and pumps")
    # 9. pipe crossings and 1 m clearance (pipes with pipes, belts and lifts; connected points excepted)
    segs = lambda pts: list(zip(pts, pts[1:]))
    ps = [(p, a, b) for p in pipes if not p.get("handRouted") for a, b in segs(p["points"])]
    lifts = [({"id": f"lift {lf['machine']}/{lf['port']}"}, (lf["x"], lf["y"], min(lf["z0"], lf["z1"])), (lf["x"], lf["y"], max(lf["z0"], lf["z1"]))) for lf in f["lifts"]]
    bs = [(b_, a, c) for b_ in belts if not b_.get("handRouted") for a, c in segs(b_["points"])] + lifts
    shared = {}
    for n in f["fluidNodes"]:
        shared[_key((n["x"], n["y"], n["z"]))] = True
    bad = []
    for i, (p, a, b) in enumerate(ps):
        for q, c, d in ps[i + 1:]:
            if p["id"] == q["id"]:
                continue
            dist, cp, cq = _seg_dist(a, b, c, d)
            if dist < 1.0 - 1e-6:
                # connected pipes: an end of one on the other, near the closest point
                ends = [e for e in (p["points"][0], p["points"][-1]) if _on(e, q["points"])] + [e for e in (q["points"][0], q["points"][-1]) if _on(e, p["points"])]
                if any(math.dist(e, cp) < 1.6 for e in ends):
                    continue
                bad.append(f"pipes {p['id']} and {q['id']} {'cross' if dist < 0.05 else f'are {dist:.2f} m apart'} near ({cp[0]:.1f}, {cp[1]:.1f}, {cp[2]:.1f})")
        for q, c, d in bs:
            dist, cp, cq = _seg_dist(a, b, c, d)
            if dist < 1.0 - 1e-6:
                bad.append(f"pipe {p['id']} and {q['id']} {'cross' if dist < 0.05 else f'are {dist:.2f} m apart'} near ({cp[0]:.1f}, {cp[1]:.1f}, {cp[2]:.1f})")
    fails += bad[:12] + ([f"... {len(bad) - 12} more pipe clearance failures"] if len(bad) > 12 else [])
    # 10. hand-routed runs (handoffs, water mains and feeds; the player lays them on the terrain) keep 1 m from every other
    # run and lift they are not joined to: a warning, the player can route around (outposts warn the same way)
    hrs = [(r, a, b) for r in belts + pipes if r.get("handRouted") for a, b in segs(r["points"])]
    others = [(r, a, b) for r in belts + pipes for a, b in segs(r["points"])] + lifts
    close = {}
    for r, a, b in hrs:
        for q, c, d in others:
            if q["id"] == r["id"] or (q["id"], r["id"]) in close:
                continue
            dist, cp, _ = _seg_dist(a, b, c, d)
            if dist >= 1.0 - 1e-6 or dist >= close.get((r["id"], q["id"]), (99.0,))[0]:
                continue
            qp = q.get("points") or []
            ends = [e for e in (r["points"][0], r["points"][-1]) if qp and _on(e, qp)] + [e for e in ((qp[0], qp[-1]) if qp else ()) if _on(e, r["points"])]
            if any(math.dist(e, cp) < 1.6 for e in ends):
                continue
            close[(r["id"], q["id"])] = (dist, cp)
    for (ri, qi), (dist, cp) in close.items():
        warn.append(f"hand-routed {ri} and {qi} {'cross' if dist < 0.05 else f'are {dist:.2f} m apart'} near ({cp[0]:.1f}, {cp[1]:.1f}, {cp[2]:.1f}): route one around the other")
    return fails, warn


def belt_networks(f):
    """Belt connectivity (undirected): belts joined at shared points, at nodes on them and through lifts."""
    parent = {}

    def find(a):
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]; a = parent[a]
        return a

    def union(a, b):
        parent[find(a)] = find(b)
    bl = f["belts"]
    for b in bl:
        find(("b", b["id"]))
    pts_of = {b["id"]: b["points"] for b in bl}
    for i, a in enumerate(bl):
        for b in bl[i + 1:]:
            if any(_on(e, b["points"]) for e in (a["points"][0], a["points"][-1])) or any(_on(e, a["points"]) for e in (b["points"][0], b["points"][-1])):
                union(("b", a["id"]), ("b", b["id"]))
    for lf in f["lifts"]:
        for z in (lf["z0"], lf["z1"]):
            pt = (lf["x"], lf["y"], z)
            for bid, pts in pts_of.items():
                if any(math.dist(pt, e) < 0.05 for e in (pts[0], pts[-1])):
                    union(("l", lf["machine"], lf["port"], lf["kind"]), ("b", bid))
        union(("l", lf["machine"], lf["port"], lf["kind"]), ("m", lf["machine"], lf["kind"], lf["port"]))
    return find


def _joined(f, bnet, pnets, pip, prod, cons, item, fluid):
    if fluid:
        po = [prod["pipeOut"][k] for k, io in enumerate(prod["io"]["pipeOut"]) if io["item"] == item]
        pi = [cons["pipeIn"][k] for k, io in enumerate(cons["io"]["pipeIn"]) if io["item"] == item]
        if not po or not pi:
            return False
        a, b = (po[0]["face"][0], po[0]["face"][1], po[0]["z"]), (pi[0]["face"][0], pi[0]["face"][1], pi[0]["z"])
        for net in pnets:
            ends = [e for pid in net for e in (pip[pid]["points"][0], pip[pid]["points"][-1])]
            if any(math.dist(a, e) < 0.05 for e in ends) and any(math.dist(b, e) < 0.05 for e in ends):
                return True
        return False
    ko = [k for k, io in enumerate(prod["io"]["out"]) if io["item"] == item]
    ki = [k for k, io in enumerate(cons["io"]["in"]) if io["item"] == item]
    if not ko or not ki:
        return False
    return bnet(("m", prod["tag"], "rise", ko[0])) == bnet(("m", cons["tag"], "drop", ki[0]))


# ---------------------------------------------------------------- CLI
def main(argv):
    gd = json.load(open(argv[1]))["gameData"]
    if "--plan" in argv:      # standalone: a solver plan, the unlock basis from the flags
        plan_path = opt(argv, "--plan", None)
        rest = [a for i, a in enumerate(argv[2:], 2) if a != "--plan" and argv[i - 1] != "--plan" and not a.startswith("--") and argv[i - 1] not in ("--tier", "--mam", "--unlocks", "--alternates")]
        outdir = rest[0]
        os.makedirs(outdir, exist_ok=True)
        plan = json.load(open(plan_path))
        if "--unlocks" in argv:
            ub = techlevel.load_unlocks(opt(argv, "--unlocks", ""))
            tl = techlevel.unlocked(gd, int(ub["tier"]), bought=ub)
            dst = os.path.join(outdir, "unlocks.json")
            if os.path.abspath(opt(argv, "--unlocks", "")) != os.path.abspath(dst):
                shutil.copyfile(opt(argv, "--unlocks", ""), dst)
            basis = {"basis": "save", "file": "unlocks.json"}
        else:
            tl = techlevel.unlocked(gd, int(opt(argv, "--tier", "9")), opt(argv, "--mam", "none"), opt(argv, "--alternates", "none"))
            basis = {"basis": "tier"}
        ctx = FA.Ctx(gd, tl, basis)
        site, links, mp_meta = None, [], None
    else:                     # base mode: the master plan's site
        mp = json.load(open(argv[2])); outdir = argv[3]
        sid = opt(argv, "--site", None)
        site = next((s for s in mp["sites"] if s["id"] == sid), None)
        if not site or site["kind"] != "production":
            print(json.dumps({"error": f"no production site {sid} in the master plan"})); sys.exit(1)
        run_dir = os.path.dirname(os.path.abspath(argv[2]))
        tl = techlevel.from_meta(gd, mp["meta"], run_dir)
        ctx = FA.Ctx(gd, tl, mp["meta"].get("unlocks"))
        plan = json.load(open(os.path.join(run_dir, site["plan"])))
        pw = mp.get("power") or {}
        site = dict(site, tieIn=pw.get("tieIn") if pw.get("source") == "grid" else None, waste=pw.get("waste"))
        links = mp["links"]
        mp_meta = {"powerLinks": [l for l in mp["links"] if l["mode"] == "power"], "demandMW": pw.get("demandMW") or {}}
        os.makedirs(outdir, exist_ok=True)
    designer = tl["designer"]
    ctx.upgrade_belts(json.loads(opt(argv, "--belt-upgrades", "{}")))
    try:
        model = build(gd, plan, ctx, designer, site, links, mp_meta)
    except BlockError as e:
        print(json.dumps({"error": str(e)})); sys.exit(1)
    model["meta"]["facility"]["unlocks"] = ctx.basis
    if not designer:
        model["stats"]["tiles"]["note"] = f"no Blueprint Designer at tier {tl['tier']}: {model['stats']['tiles']['sizeM']:g} m build sections, built by hand"
    g = FA.check(model, ctx, designer, plan=plan)
    sys.path.insert(0, HERE)
    import verify
    gates = {"G1 plan": verify.g1(plan), "G2 facility": g["G2 facility"]}
    json.dump(model, open(os.path.join(outdir, "layout.json"), "w"), indent=1)
    json.dump(gates, open(os.path.join(outdir, "gates.json"), "w"), indent=1)
    st = model["stats"]
    print(json.dumps({"site": model["meta"]["facility"]["id"], "size": [st["building"]["lengthM"], st["building"]["widthM"], st["building"]["heightM"]],
                      "machines": st["elements"]["machines"], "tiles": st["tiles"]["count"], "G1": gates["G1 plan"]["pass"], "G2": g["G2 facility"]["pass"],
                      "failed": g["G2 facility"]["failed"][:6], "warnings": len(g["G2 facility"]["warnings"])}))


if __name__ == "__main__":
    main(sys.argv)
