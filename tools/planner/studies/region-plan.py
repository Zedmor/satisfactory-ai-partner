"""L2, the regional network (docs/23): districts from the resource nodes, a hub box per region and a station box per
district on flat dry ground, and the rail network that joins them to L1's trunk and the central hub, with each line's
track (double, or single with passing loops), its signals and its capacity.

High level and approximate. The terrain is the viewer run's interpolated grid; new lines are routed on it at a coarse
cell (route.py); boxes are placed with find-site.py; signals are counted from the rules of docs/23, not placed one by one.
It starts from the L1 master plan's trunk (its rail links are kept as they are) and grows the network from there.

Two levels: resource districts (complete-linkage groups of nodes), each with a station box (its door); and a few regions
(Ward groups of districts), each with a hub box at its main district. A box is a reserved plot with a rail side, not a
design: what stands in it is chosen when the region is built. The trunk (double track) joins the hub boxes to L1's trunk
and the central hub; branches (single track with passing loops, double when busy) join the station boxes to the nearest
point of the network. Small groups are outposts, served by truck. The knobs are in the requirements file
(requirements/l2-region.json); its trunkFrom (L1's master plan) is resolved from tools/planner.

Usage: python3 -I studies/region-plan.py <sf-game-data.json> <viewer-run> <l2-region.json> <out-dir> [--cell 24] [--no-route]
           [--viewer <viewer-run> [--name l2]]   (also lists it in the viewer's Plans tab: plans/<name>/plan.json)
Writes <out-dir>/region-plan.json, region-plan.md and region-map.png.
"""
import json
import math
import os
import subprocess
import sys

import numpy as np
from scipy.cluster.hierarchy import fcluster, linkage

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import ground as GR  # noqa: E402
import hub as HB  # noqa: E402   (only for L1's central hub: its pad and reserved plot)
import route as RT  # noqa: E402

W8 = {"impure": 1, "normal": 2, "pure": 4}
NAME = {"OreIron": "iron", "OreCopper": "copper", "Stone": "limestone", "Coal": "coal", "OreGold": "caterium",
        "RawQuartz": "quartz", "Sulfur": "sulfur", "OreBauxite": "bauxite", "OreUranium": "uranium", "SAM": "SAM",
        "LiquidOil": "oil", "NitrogenGas": "nitrogen", "Water": "water wells"}
COLOR = {"iron": "#c0504d", "copper": "#e46c0a", "limestone": "#d9d9d9", "coal": "#262626", "caterium": "#ffc000",
         "quartz": "#ff66cc", "sulfur": "#e8f000", "bauxite": "#8b4513", "uranium": "#00e000", "SAM": "#7030a0",
         "oil": "#1f1f7a", "nitrogen": "#66ccff", "water wells": "#0070c0", "geothermal": "#ff0000"}
# how much a node of each resource says about a district's role (rare and specific resources weigh more)
ROLE_W = {"uranium": 4.0, "bauxite": 2.5, "sulfur": 2.0, "SAM": 1.5, "oil": 1.5, "quartz": 1.5, "caterium": 1.5,
          "nitrogen": 1.0, "copper": 1.0, "coal": 1.0, "iron": 0.8, "limestone": 0.5}
ROLE = {"uranium": ("Nuclear", "uranium fuel rods and nuclear power; waste stored on site, away from the towns", True),
        "bauxite": ("Aluminium", "alumina, aluminium ingots, Alclad sheet, casings (water, coal and quartz in)", True),
        "sulfur": ("Sulfur", "batteries, black powder, compacted coal, rocket fuel", True),
        "SAM": ("SAM", "tier 9: reanimated SAM, converters, ficsite", False),
        "oil": ("Oil", "plastic, rubber, fuel and fuel power, petroleum coke", True),
        "quartz": ("Quartz", "quartz crystal, silica, crystal oscillators", False),
        "caterium": ("Caterium", "quickwire, high-speed connectors, AI limiters", False),
        "nitrogen": ("Nitrogen", "nitric acid, cooling systems, the particle accelerators", True),
        "copper": ("Copper", "copper ingots, sheet, wire, cable", False),
        "coal": ("Coal and steel", "coal power, steel (iron in by train)", True),
        "iron": ("Iron", "iron ingots, plates, rods, screws, reinforced plates", False),
        "limestone": ("Concrete", "concrete, encased beams", False)}
TRAIN_M = 160.0        # the longest train on the network: 2 locomotives and 6 cars (bulk); the milk run is 1 + 4 + 1
BLOCK_M = 400.0        # block length on double track: at least 2.5 of the longest train
LOOP_EVERY_M = 1800.0  # single track: a passing loop at most this far apart
LOOP_M = 300.0         # a passing loop's length: the longest train with room to stop clear of the switches
V = 25.0               # m/s, planning speed (90 km/h; the game's top speed is 120)
MILK_TPH = 4           # trains an hour each way between the central hub and each regional hub: a milk run every 15 min
DOOR_TPH = 2           # trains an hour each way between a district's door and its regional hub
SIDING_TPH = 15        # trains an hour a dead-end hub siding takes (one train at a time, about 4 min in, dock, out)
JUNCTION_BOX = (250.0, 150.0)   # reserved for a grade-separated junction (flyover)


def opt(k, d=None):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d


def cellidx(G, x, y):
    t = G.t
    c = (t["east"] - t["west"]) / (t["nx"] - 1)
    return (np.clip(np.round((np.asarray(y) - t["north"]) / c).astype(int), 0, t["ny"] - 1),
            np.clip(np.round((np.asarray(x) - t["west"]) / c).astype(int), 0, t["nx"] - 1))


def water_mask(G):
    """The sea (ground at or below sea level + 1 m) and the lakes (cells near a lake point at its level)."""
    sea = max(set(G.water), key=list(G.water).count)
    m = G.h <= sea + 1.0
    for x, y, lv in G.lakes:
        i, j = cellidx(G, x, y)
        r = 6
        sub = G.h[max(0, i - r):i + r + 1, max(0, j - r):j + r + 1]
        m[max(0, i - r):i + r + 1, max(0, j - r):j + r + 1] |= np.abs(sub - lv) < 1.5
    return m, sea


def near_water(G, mask, x, y, rmax=1500.0):
    t = G.t
    c = (t["east"] - t["west"]) / (t["nx"] - 1)
    i, j = cellidx(G, x, y)
    i, j = int(i), int(j)
    r = int(rmax / c)
    i0, j0 = max(0, i - r), max(0, j - r)
    sub = mask[i0:i + r + 1, j0:j + r + 1]
    if not sub.any():
        return None
    ii, jj = np.nonzero(sub)
    return float((np.hypot(ii + i0 - i, jj + j0 - j) * c).min())


def find_plot(gd, vrun, near, size, keep_out, radius=600, dist_w=0.01, max_range=24):
    args = [sys.executable, "-I", os.path.join(HERE, "find-site.py"), gd, vrun, "--near", f"{near[0]:.0f},{near[1]:.0f}",
            "--size", f"{size[0]:.0f},{size[1]:.0f}", "--radius", str(radius), "--step", "24", "--max-range", str(max_range), "--top", "1",
            "--dist-weight", str(dist_w), "--json"]
    for k in keep_out:
        args += ["--keep-out", ",".join(f"{v:.0f}" for v in k)]
    r = subprocess.run(args, capture_output=True, text=True)
    try:
        best = json.loads(r.stdout)
    except ValueError:
        return None
    return best[0] if best else None


def terrain_cost(G, a, b, mask):
    """Rough cost of a straight line: its length, plus the climb past 6 % and the water to bridge, both made dear."""
    L = math.dist(a[:2], b[:2])
    n = max(2, int(L / 30))
    xs, ys = np.linspace(a[0], b[0], n), np.linspace(a[1], b[1], n)
    z = G.z(xs, ys)
    climb = float(np.abs(np.diff(z)).sum())
    wet = float(mask[cellidx(G, xs, ys)].mean()) * L
    return L + max(0.0, climb - 0.06 * L) * 8.0 + wet * 3.0


def track_signals(kind, L, loops):
    """Signals on a line, junctions and stations apart (docs/23).
    double: one-way tracks, a block signal every BLOCK_M on each.
    single: two-way; each passing loop and each line end has a path signal facing into the single section ahead and a
    block signal on the other track facing out of it (that pair makes each loop track one-way: right-hand running)."""
    if kind == "double":
        return {"block": 2 * max(1, int(L // BLOCK_M)), "path": 0}
    if kind == "single":
        return {"block": 2 * loops + 2, "path": 2 * loops + 2}
    return {"block": 0, "path": 0}


def capacity(kind, L, loops):
    """Trains an hour each way: double track by block headway; single track by the longest section, used in turn."""
    if kind == "double":
        return int(3600 / ((BLOCK_M + TRAIN_M) / V + 10.0))
    sec = L / (loops + 1)
    return int(3600 / (2 * (sec / V + 30.0)))


def main():
    gd, vrun, qpath, out = sys.argv[1:5]
    os.makedirs(out, exist_ok=True)
    Q = json.load(open(qpath))
    std = Q.get("standard", {})
    globals().update({k: float(std[j]) if k not in ("MILK_TPH", "DOOR_TPH", "SIDING_TPH") else int(std[j]) for k, j in (
        ("TRAIN_M", "longestTrainM"), ("BLOCK_M", "blockM"), ("LOOP_EVERY_M", "loopEveryM"), ("LOOP_M", "loopM"), ("V", "speedMps"),
        ("MILK_TPH", "milkRunTrainsPerHour"), ("DOOR_TPH", "doorTrainsPerHour"), ("SIDING_TPH", "sidingTrainsPerHour")) if j in std})
    if "junctionReserveM" in std:
        globals()["JUNCTION_BOX"] = tuple(std["junctionReserveM"])
    grade = float(std.get("maxGrade", 0.08))
    cx, cy = Q["region"]["center"]
    R = float(Q["region"]["radiusM"])
    span = float(Q["districts"]["spanM"])
    cell = float(opt("--cell", "24"))
    hbox, dbox = Q["hubBox"], Q["doorBox"]
    mpath = os.path.join(HERE, "..", Q["trunkFrom"])
    G = GR.Ground(vrun)
    mask, sea = water_mask(G)
    D = json.load(open(gd))
    world = json.load(open(os.path.join(vrun, "world.json")))
    mp = json.load(open(mpath))
    # ---------------- resource nodes in the region
    used = {n["id"] for n in world.get("nodes", []) if n.get("used")}
    nodes = []
    for n in D["resourceNodes"]:
        x, y = n["x"] / 100.0, n["y"] / 100.0
        if math.hypot(x - cx, y - cy) > R or n["kind"] == "frackingCore":
            continue
        rc = (n.get("resourceClass") or "").replace("Desc_", "").replace("_C", "")
        res = "geothermal" if n["kind"] == "geyser" else NAME.get(rc, rc)
        pur = n.get("purity") or "normal"
        nodes.append({"id": n["id"], "res": res, "purity": pur, "kind": n["kind"], "at": [x, y, n["z"] / 100.0],
                      "w": W8.get(pur, 2), "used": n["id"] in used})
    wells = [n for n in nodes if n["res"] == "water wells"]
    geo = [n for n in nodes if n["res"] == "geothermal"]
    solid = [n for n in nodes if n["res"] not in ("water wells", "geothermal")]
    # ---------------- districts: complete-linkage groups no wider than `span`
    P = np.array([n["at"][:2] for n in solid])
    lab = fcluster(linkage(P, "complete"), t=span, criterion="distance")
    groups = {}
    for n, k in zip(solid, lab):
        groups.setdefault(int(k), []).append(n)
    allD = []
    for g in groups.values():
        wsum = sum(n["w"] for n in g)
        gx = sum(n["at"][0] * n["w"] for n in g) / wsum
        gy = sum(n["at"][1] * n["w"] for n in g) / wsum
        res = {}
        for n in g:
            r = res.setdefault(n["res"], {"pure": 0, "normal": 0, "impure": 0, "w": 0, "used": 0})
            r[n["purity"]] += 1
            r["w"] += n["w"]
            r["used"] += n["used"]
        score = sorted(((r["w"] * ROLE_W.get(k, 1.0), k) for k, r in res.items()), reverse=True)
        top = score[0][1]
        role, makes, wet = ROLE[top]
        if top == "iron" and res.get("coal", {}).get("w", 0) >= 4:
            role, makes, wet = "Iron and steel", "iron plates, rods, screws; steel ingots, beams and pipes (coal on site)", True
        second = score[1][1] if len(score) > 1 and score[1][0] >= 0.5 * score[0][0] else None
        allD.append({"at": [round(gx), round(gy)], "weight": wsum, "nodes": len(g), "resources": res, "role": role,
                     "second": second, "makes": makes, "needsWater": wet, "usedNodes": sum(n["used"] for n in g),
                     "spanM": round(max((math.dist(a["at"][:2], b["at"][:2]) for a in g for b in g), default=0)),
                     "geysers": sum(1 for q in geo if math.dist(q["at"][:2], (gx, gy)) < span / 2),
                     "pts": [[round(n["at"][0]), round(n["at"][1])] for n in g]})
    allD.sort(key=lambda d: -d["weight"])
    mw = Q["districts"].get("minWeight", 12)
    planned = [(s["id"], (s["x"], s["y"])) for s in mp["sites"] if s["kind"] in ("station", "yard")]
    for d in allD:
        d["planned"] = sorted({sid for sid, p in planned for q in d["pts"] if math.dist(p, q) < 250})
    districts = [d for d in allD if d["weight"] >= mw or d["planned"]]
    outposts = [d for d in allD if d not in districts]
    # ---------------- the L1 trunk: its stations and rail links, kept as planned
    sites = {s["id"]: s for s in mp["sites"]}
    hub0 = sites["HUB"]
    g0 = HB.geometry(hub0)
    rails = [l for l in mp["links"] if l.get("mode") == "rail"]
    stn = {}
    for l in rails:
        for e, p in ((l["from"], l["points"][0]), (l["to"], l["points"][-1])):
            stn.setdefault(e, [p[0], p[1], p[2]])
    keep = [(g0["pad"]["x0"], g0["pad"]["x1"], g0["pad"]["y0"], g0["pad"]["y1"])]
    if g0.get("expansion"):
        keep.append((g0["expansion"]["x0"], g0["expansion"]["x1"], g0["expansion"]["y0"], g0["expansion"]["y1"]))
    central = {"id": "HUB", "role": "Central hub (L1)", "box": [round(v) for v in keep[0]], "reserved": [round(v) for v in keep[1]] if len(keep) > 1 else None,
               "at": [hub0["x"], hub0["y"]], "z": hub0["z"],
               "makes": "the building materials for the whole base; F1 and the production district P7 beside it. Designed in L1 (HM-1 L, a second module reserved)"}
    # Don't reserve a district station on top of another project's dock, works or intake.
    keep.extend(Q.get("keepOut", []))
    for file in Q.get("reserveSitesFrom", []):
        with open(os.path.join(HERE, "..", file)) as source:
            for site in json.load(source)["sites"]:
                keep.append(tuple(site[k] for k in ("x0", "x1", "y0", "y1")))
    for k, d in enumerate(districts):
        d["id"] = f"D{k + 1:02d}"
        w_ = near_water(G, mask, *d["at"])
        nw = [n for n in wells if math.dist(n["at"][:2], d["at"]) < 900]
        if w_ is not None and w_ < 500:
            plan = f"extractors at the water, {w_:.0f} m"
        elif nw:
            plan = f"{len(nw)} water wells within 900 m (pressurizer)"
        else:
            plan = "no water near: keep the wet steps elsewhere, or pipe it in"
        d["water"] = {"nearestM": None if w_ is None else round(w_), "wellsWithin900m": len(nw), "plan": plan}
        near_st = min(((math.dist(p[:2], d["at"]), s) for s, p in stn.items() if s != "HUB"), default=(1e9, None))
        d["l1Station"] = near_st[1] if near_st[0] < 450 else None
    # ---------------- regions: districts grouped (Ward) into a few, each with a regional hub at its main district
    C = np.array([d["at"] for d in districts], float)
    nreg = int(Q["regions"]["count"])
    rl = fcluster(linkage(C, "ward"), t=nreg, criterion="maxclust")
    c_k = int(rl[int(np.argmin([math.dist(d["at"], central["at"]) for d in districts]))])
    regions = []
    for k in sorted(set(int(v) for v in rl)):
        ds = [d for d, q in zip(districts, rl) if int(q) == k]
        wsum = sum(d["weight"] for d in ds)
        reg = {"districts": [d["id"] for d in ds], "weight": wsum, "central": k == c_k,
               "at": [round(sum(d["at"][0] * d["weight"] for d in ds) / wsum), round(sum(d["at"][1] * d["weight"] for d in ds) / wsum)],
               "main": max(ds, key=lambda d: d["weight"])["id"], "kinds": sorted(set().union(*[d["resources"].keys() for d in ds])),
               "geysers": sum(d["geysers"] for d in ds)}
        kinds = reg["kinds"]
        reg["power"] = [p for p, ok in (("coal", "coal" in kinds), ("fuel (oil)", "oil" in kinds), ("nuclear", "uranium" in kinds),
                                         (f"geothermal ({reg['geysers']} geysers)", reg["geysers"] > 0)) if ok]
        for d in ds:
            d["region"] = reg
        regions.append(reg)
    compass = ["North", "North-east", "East", "South-east", "South", "South-west", "West", "North-west"]
    seen = {}
    for reg in sorted(regions, key=lambda r: (not r["central"], math.atan2(r["at"][0] - central["at"][0], -(r["at"][1] - central["at"][1])) % (2 * math.pi))):
        if reg["central"]:
            reg["name"] = "Centre"
        else:
            ang = math.degrees(math.atan2(reg["at"][0] - central["at"][0], -(reg["at"][1] - central["at"][1]))) % 360
            nm = compass[int(((ang + 22.5) % 360) // 45)]
            seen[nm] = seen.get(nm, 0) + 1
            reg["name"] = nm if seen[nm] == 1 else f"{nm} {seen[nm]}"
    regions.sort(key=lambda r: (not r["central"], -r["weight"]))
    for k, reg in enumerate(regions):
        reg["id"] = f"R{k}"
    dmap = {d["id"]: d for d in districts}
    # ---------------- a hub box per region, and a station box per district (docs/18: a district's only door)
    def put(at, box, dw):
        size = tuple(box["size"])
        p = find_plot(gd, vrun, at, size, keep, box.get("searchM", 400), dw, box.get("maxRangeM", 24)) or \
            find_plot(gd, vrun, at, size, keep, 2 * box.get("searchM", 400), dw / 2, 1.5 * box.get("maxRangeM", 24))
        if p:
            keep.append((p["center"][0] - size[0] / 2, p["center"][0] + size[0] / 2, p["center"][1] - size[1] / 2, p["center"][1] + size[1] / 2))
            return {"at": p["center"][:2], "z": p["center"][2], "size": list(size), "rangeM": p.get("rangeM"), "fillAvgM": p.get("fillAvgM"),
                    "fromM": round(math.dist(p["center"][:2], at))}
        z = float(G.z(np.array([at[0]]), np.array([at[1]]))[0])
        return {"at": [round(at[0]), round(at[1])], "z": round(z), "size": list(size), "rangeM": None, "fromM": 0,
                "note": "no flat dry plot near: a stepped pad, or terraces"}
    for reg in regions:
        if reg["central"]:
            reg["hub"] = {"id": "HUB", "at": central["at"], "z": central["z"], "note": "L1's hub"}
            continue
        m = dmap[reg["main"]]
        near = stn[m["l1Station"]][:2] if m.get("l1Station") else m["at"]
        reg["hub"] = {"id": f"HUB-{reg['id']}", **put(near, hbox, 0.1)}
        m["door"] = {"kind": "hub box", "id": reg["hub"]["id"]}
    for d in districts:
        if d.get("door"):
            continue
        if d["region"]["central"] and math.dist(d["at"], central["at"]) < 700:
            d["door"] = {"kind": "the central hub (belt or truck)", "id": "HUB"}
        else:
            d["door"] = {"kind": "station box", "id": f"ST-{d['id']}", **put(d["at"], dbox, 0.05)}
    for o in outposts:
        best = min(((math.dist(o["at"], d["door"].get("at") or central["at"]), d["door"]["id"]) for d in districts), default=(None, None))
        o["nearest"] = {"door": best[1], "m": None if best[0] is None else round(best[0])}
        o["serve"] = f"truck to {best[1]} ({best[0]:.0f} m)" if best[0] is not None and best[0] < 1500 else "a branch station when it is needed"
    # ---------------- the network: L1 fixed; the trunk to every regional hub (double); branches to the doors
    N = [{"id": s, "at": p[:2], "z": p[2], "kind": "l1"} for s, p in stn.items()]
    for reg in regions:
        if not reg["central"]:
            N.append({"id": reg["hub"]["id"], "at": reg["hub"]["at"], "z": reg["hub"]["z"], "kind": "rhub", "region": reg})
    for d in districts:
        if d["door"]["kind"] == "station box":
            N.append({"id": d["door"]["id"], "at": d["door"]["at"], "z": d["door"]["z"], "kind": "door", "district": d})
    idx = {n["id"]: k for k, n in enumerate(N)}
    par = list(range(len(N)))

    def f(a):
        while par[a] != a:
            par[a] = par[par[a]]
            a = par[a]
        return a
    tree = []
    for l in rails:
        a, b = idx[l["from"]], idx[l["to"]]
        par[f(a)] = f(b)
        tree.append((a, b, 0.0, l))
    cost = {}

    def cst(a, b):
        a, b = min(a, b), max(a, b)
        if (a, b) not in cost:
            cost[(a, b)] = terrain_cost(G, N[a]["at"] + [N[a]["z"]], N[b]["at"] + [N[b]["z"]], mask)
        return cost[(a, b)]
    # distance from the central hub along L1's links
    droot = {idx["HUB"]: 0.0}
    todo = [idx["HUB"]]
    while todo:
        u = todo.pop()
        for l in rails:
            for x, y in ((l["from"], l["to"]), (l["to"], l["from"])):
                if idx[x] == u and (idx[y] not in droot or droot[idx[y]] > droot[u] + l["lengthM"]):
                    droot[idx[y]] = droot[u] + l["lengthM"]
                    todo.append(idx[y])

    def attach(kind, ok, tag, alpha):
        """Prim-Dijkstra: join the nodes of `kind` one at a time, each where its link costs least, plus alpha x the
        network distance from that point back to the central hub (alpha 0: the cheapest tree; 1: the shortest paths)."""
        pairs = []
        left = [k for k, n in enumerate(N) if n["kind"] == kind and k not in droot]
        while left:
            best = None
            for b in left:
                for a in list(droot):
                    if ok(N[a]):
                        c = cst(a, b)
                        pairs.append((c, a, b))
                        sc = c + alpha * droot[a]
                        if best is None or sc < best[0]:
                            best = (sc, a, b, c)
            if best is None:
                break
            _, a, b, c = best
            tree.append((a, b, c, tag))
            droot[b] = droot[a] + c
            left.remove(b)
        return sorted(set(pairs))
    trunkish = lambda n: n["kind"] in ("l1", "rhub") and n["id"] != "HUB"     # the central hub's siding is a dead end: no line leaves it
    tpairs = attach("rhub", trunkish, "trunk", float(Q.get("network", {}).get("trunkAlpha", 0.5)))
    bpairs = attach("door", lambda n: n["id"] != "HUB", "branch", float(Q.get("network", {}).get("branchAlpha", 0.4)))
    adj = {k: [] for k in range(len(N))}
    for a, b, _, _ in tree:
        adj[a].append(b)
        adj[b].append(a)
    root = idx["HUB"]
    parent, order = {root: None}, [root]
    for u in order:
        for v in adj[u]:
            if v not in parent:
                parent[v] = u
                order.append(v)
    beyond = {k: ([N[k]["id"]] if N[k]["kind"] in ("rhub", "door") else []) for k in range(len(N))}
    for u in reversed(order):
        if parent[u] is not None:
            beyond[parent[u]] += beyond[u]

    def tree_len(a, b):
        dist = {a: 0.0}
        st = [a]
        while st:
            u = st.pop()
            for v in adj[u]:
                if v not in dist:
                    dist[v] = dist[u] + math.dist(N[u]["at"], N[v]["at"])
                    st.append(v)
        return dist.get(b, 1e9)
    inT = {tuple(sorted((a, b))) for a, b, _, _ in tree}
    # a second way round: the links that most shorten the way through the tree (reserved corridors, built when needed)
    rings = sorted(((tree_len(a, b) / max(c, 1.0), a, b, c) for c, a, b in tpairs + bpairs
                    if tuple(sorted((a, b))) not in inT and 600 < math.dist(N[a]["at"], N[b]["at"]) and c < 2500), reverse=True)
    if "--debug" in sys.argv:
        print("rings", [(round(g, 2), N[a]["id"], N[b]["id"], round(c)) for g, a, b, c in rings[:8]], file=sys.stderr)
    picked = []
    for gain, a, b, c in rings:
        if gain < 1.6 or len(picked) >= 4:
            break
        if all({a, b}.isdisjoint({p[1], p[2]}) for p in picked):
            picked.append((gain, a, b, c))
    lines = []
    for a, b, c, tag in tree + [(p[1], p[2], p[3], "ring") for p in picked]:
        child = b if parent.get(b) == a else a if parent.get(a) == b else None
        bey = beyond[child] if child is not None else []
        n_rh = sum(1 for i in bey if i.startswith("HUB-"))
        n_door = len(bey) - n_rh
        ln = {"from": N[a]["id"], "to": N[b]["id"], "beyond": bey, "straightM": round(math.dist(N[a]["at"], N[b]["at"]))}
        pa_, pb_ = N[a]["at"] + [N[a]["z"]], N[b]["at"] + [N[b]["z"]]
        if isinstance(tag, dict):
            l1 = tag
            ln.update({"id": l1["id"], "source": "L1", "role": "trunk", "lengthM": l1["lengthM"], "routed": "route" in l1 or bool(l1.get("existing")),
                       "existing": bool(l1.get("existing")), "deferred": bool(l1.get("future")), "points": [p[:3] for p in l1["points"]],
                       **{k: v for k, v in (l1.get("route") or {}).items()
                          if k in ("steepestGrade", "minClearM", "minRadiusM", "maxAboveGroundM", "gradeMax")}})
            ln["kind"] = "single" if l1.get("tracks", 2) == 1 else "double"
            if ln["existing"]:
                ln["note"] = "the save's single track: two-way with path signals at both ends until it is doubled beside the old track"
        else:
            ln.update({"id": f"RN-{len(lines) + 1:02d}", "source": "new", "role": {"trunk": "trunk", "branch": "branch", "ring": "ring"}[tag], "existing": False})
            r = None
            if "--no-route" not in sys.argv:
                for gr, cl in ((grade, cell), (grade + 0.02, cell), (grade + 0.02, cell * 2)):
                    r = RT.route(G, pa_, pb_, grade=gr, cell=cl, radius=150.0, margin=500.0, cross_cost=80.0)
                    if "points" in r:
                        break
            if r and "points" in r:
                pts = r["points"]
                wet = sum(math.dist(p[:2], q[:2]) for p, q in zip(pts, pts[1:]) if mask[cellidx(G, p[0], p[1])])
                cum = np.concatenate([[0], np.cumsum([math.dist(p[:2], q[:2]) for p, q in zip(pts, pts[1:])])])
                ends = [abs(q[2] - p[2]) for k, (p, q) in enumerate(zip(pts, pts[1:])) if cum[k] <= 50 or cum[k + 1] >= cum[-1] - 50]
                ln.update({"lengthM": r["lengthM"], "routed": True, "steepestGrade": r["steepestGrade"],
                           "minClearM": r["minClearM"], "gradeMax": grade,
                           "endStepM": round(max(ends, default=0.0), 1),
                           "maxAboveGroundM": r["maxAboveGroundM"], "viaductM": r["aboveGround8mM"], "overWaterM": round(wet),
                           "minRadiusM": r.get("minRadiusM"), "points": [p[:3] for p in pts]})
            else:
                ln.update({"lengthM": round(math.dist(pa_[:2], pb_[:2]) * 1.2), "routed": False, "points": [pa_, pb_]})
        ln["plannedTrainsPerHour"] = MILK_TPH * n_rh + (DOOR_TPH * n_door if ln["role"] == "branch" or n_rh == 0 else 0)
        L = ln["lengthM"]
        if ln["source"] == "new":
            if ln["role"] == "ring":
                ln["kind"] = "reserved"
            elif ln["role"] == "trunk":
                ln["kind"] = "double"
            else:
                loops = int(L // LOOP_EVERY_M)
                ln["kind"] = "double" if n_door >= 3 or ln["plannedTrainsPerHour"] > 0.5 * capacity("single", L, loops) else "single"
        loops = int(L // LOOP_EVERY_M) if ln["kind"] == "single" else 0
        ln["passingLoops"] = loops
        ln["signals"] = track_signals(ln["kind"], L, loops)
        ln["capacityTrainsPerHour"] = capacity(ln["kind"], L, loops) if ln["kind"] != "reserved" else None
        ln["trackM"] = 0 if ln["kind"] == "reserved" else round(L * (2 if ln["kind"] == "double" else 1) + loops * LOOP_M)
        if ln["kind"] == "single":
            ln["doubleWhen"] = f"more than {int(0.6 * ln['capacityTrainsPerHour'])} trains an hour each way, or a third door beyond it"
        lines.append(ln)
    # junctions: where three or more lines meet
    deg = {}
    for ln in lines:
        if ln["kind"] != "reserved":
            for e in (ln["from"], ln["to"]):
                deg[e] = deg.get(e, 0) + 1
    junctions = []
    for n in N:
        k = deg.get(n["id"], 0)
        if k < 3:
            continue
        arms = [ln for ln in lines if ln["kind"] != "reserved" and n["id"] in (ln["from"], ln["to"])]
        dbl = sum(1 for ln in arms if ln["kind"] == "double")
        junctions.append({"at": n["id"], "xy": [round(v) for v in n["at"]], "arms": k, "doubleArms": dbl,
                          "signals": {"path": k + dbl, "block": k + dbl},
                          "reserve": f"{JUNCTION_BOX[0]:.0f} x {JUNCTION_BOX[1]:.0f} m for a flyover" if dbl >= 3 else "flat"})
    stations = [{"at": n["id"], "signals": {"path": 3, "block": 3}} for n in N if n["kind"] in ("rhub", "door") or n["id"] == "HUB"
                or (n["id"] in sites and sites[n["id"]]["kind"] in ("yard",))]
    tot = {k: sum(x["signals"][k] for x in lines + junctions + stations) for k in ("block", "path")}
    n_rh = sum(1 for r in regions if not r["central"])
    central_doors = sum(1 for d in districts if d["region"]["central"] and d["door"]["kind"] == "station box")
    hub_tph = MILK_TPH * n_rh + DOOR_TPH * central_doors
    central["siding"] = {"trainsPerHour": hub_tph, "perSiding": SIDING_TPH, "sidingsNeeded": math.ceil(hub_tph / SIDING_TPH),
                         "note": "a dead-end siding holds one train at a time: in, dock, out, about 4 minutes"}
    for d in districts:
        d.pop("region", None)
    res = {"meta": {"project": Q.get("project"), "title": Q.get("title"), "center": [cx, cy], "radiusM": R, "spanM": span, "regions": nreg, "sea": sea,
                    "hubBox": hbox, "doorBox": dbox, "trunkFrom": Q["trunkFrom"],
                    "note": "high level and approximate: viewer terrain, coarse routes, signals counted by rule (docs/23)",
                    "standard": {"longestTrainM": TRAIN_M, "blockM": BLOCK_M, "loopEveryM": LOOP_EVERY_M, "loopM": LOOP_M, "speedMps": V,
                                 "milkRunTrainsPerHour": MILK_TPH, "doorTrainsPerHour": DOOR_TPH, "sidingTrainsPerHour": SIDING_TPH}},
           "central": central, "regions": regions, "districts": districts, "outposts": outposts,
           "geothermal": [{"at": [round(n["at"][0]), round(n["at"][1])], "purity": n["purity"]} for n in geo],
           "lines": lines, "junctions": junctions, "stations": stations, "signalsTotal": tot,
           "newTrackKm": round(sum(l["trackM"] for l in lines if l["source"] != "L1") / 1000, 1),
           "routeKm": round(sum(l["lengthM"] for l in lines if l["kind"] != "reserved") / 1000, 1)}
    json.dump(res, open(os.path.join(out, "region-plan.json"), "w"), indent=1)
    draw(G, mask, nodes, res, world, mp, os.path.join(out, "region-map.png"), cx, cy, R)
    write_md(res, os.path.join(out, "region-plan.md"))
    if opt("--viewer"):
        to_viewer(res, Q, G, D["gameData"], out, opt("--viewer"), opt("--name", "l2"))
    print(json.dumps({"regions": len(regions), "districts": len(districts), "outposts": len(outposts), "lines": len(lines),
                      "routeKm": res["routeKm"], "newTrackKm": res["newTrackKm"], "signals": tot, "hubSiding": central["siding"],
                      "map": os.path.join(out, "region-map.png")}))


def draw(G, mask, nodes, res, world, mp, png, cx, cy, R):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LightSource, ListedColormap
    from matplotlib.lines import Line2D
    from scipy.spatial import ConvexHull
    t = G.t
    c = (t["east"] - t["west"]) / (t["nx"] - 1)
    x0, x1, y0, y1 = cx - R, cx + R, cy - R, cy + R
    j0, j1 = max(0, int((x0 - t["west"]) / c)), min(t["nx"], int((x1 - t["west"]) / c))
    i0, i1 = max(0, int((y0 - t["north"]) / c)), min(t["ny"], int((y1 - t["north"]) / c))
    H, M = G.h[i0:i1, j0:j1], mask[i0:i1, j0:j1]
    ext = [t["west"] + j0 * c, t["west"] + j1 * c, t["north"] + i1 * c, t["north"] + i0 * c]
    fig, ax = plt.subplots(figsize=(17, 17))

    def box(at, size, fc, ec, lw, z):
        ax.add_patch(plt.Rectangle((at[0] - size[0] / 2, at[1] - size[1] / 2), size[0], size[1], fc=fc, ec=ec, lw=lw, alpha=0.9, zorder=z))
    land = plt.cm.terrain(np.linspace(0.25, 1.0, 256))
    ls = LightSource(azdeg=315, altdeg=40)
    rgb = ls.shade(np.clip(H, 0, 450), cmap=ListedColormap(land), vert_exag=1.5, blend_mode="soft", vmin=0, vmax=450)
    rgb[M] = [0.55, 0.75, 0.95, 1.0]
    ax.imshow(rgb, extent=ext, origin="upper")
    ax.contour(np.linspace(ext[0], ext[1], H.shape[1]), np.linspace(ext[3], ext[2], H.shape[0]), np.where(M, np.nan, H),
               levels=range(0, 500, 50), colors="k", linewidths=0.3, alpha=0.35)
    # regions: the hull of their districts' nodes
    pal = ["#ffd700", "#1f77b4", "#2ca02c", "#d62728", "#9467bd", "#8c564b", "#e377c2", "#17becf", "#bcbd22"]
    dmap = {d["id"]: d for d in res["districts"]}
    for k, reg in enumerate(res["regions"]):
        pts = np.array([p for i in reg["districts"] for p in dmap[i]["pts"]], float)
        col = pal[k % len(pal)]
        if len(pts) >= 3:
            hl = ConvexHull(pts)
            poly = np.vstack([pts[hl.vertices], pts[hl.vertices[:1]]])
            ax.fill(poly[:, 0], poly[:, 1], color=col, alpha=0.10, zorder=2)
            ax.plot(poly[:, 0], poly[:, 1], "--", color=col, lw=1.4, alpha=0.9, zorder=2)
        ax.text(reg["at"][0], reg["at"][1] + 90, f"{reg['id']} {reg['name'].upper()}", fontsize=12, ha="center", color="black", weight="bold",
                alpha=0.75, zorder=3)
    r = world["lines"].get("rails", [])
    for k in range(0, len(r) - 5, 6):
        ax.plot([r[k], r[k + 3]], [r[k + 1], r[k + 4]], "-", color="black", lw=1.2, zorder=5)
    for name in COLOR:
        ps = [n for n in nodes if n["res"] == name]
        if ps:
            ax.scatter([p["at"][0] for p in ps], [p["at"][1] for p in ps], s=[8 + 7 * p["w"] for p in ps], c=COLOR[name],
                       edgecolors="black", linewidths=0.3, label=name, zorder=4, marker="^" if name in ("water wells", "geothermal") else "o")
    for ln in res["lines"]:
        xs, ys = [p[0] for p in ln["points"]], [p[1] for p in ln["points"]]
        col = "#7a0000" if ln["source"] == "L1" else "#c00000"
        if ln["kind"] == "double":
            ax.plot(xs, ys, "-", color=col, lw=4.5, zorder=6, solid_capstyle="round")
            ax.plot(xs, ys, "-", color="white", lw=1.0, zorder=7)
        elif ln["kind"] == "single":
            ax.plot(xs, ys, "-", color=col, lw=2.2, zorder=6)
        else:
            ax.plot(xs, ys, "--", color=col, lw=2.0, zorder=6, alpha=0.85)
        pts = np.array([p[:2] for p in ln["points"]], float)
        if len(pts) < 2:
            continue
        seg = np.hypot(*np.diff(pts, axis=0).T)
        cum = np.concatenate([[0], np.cumsum(seg)])

        def at(s):
            k = min(len(seg) - 1, max(0, int(np.searchsorted(cum, s) - 1)))
            return pts[k] + (pts[k + 1] - pts[k]) * ((s - cum[k]) / max(seg[k], 1e-6))
        if ln["source"] != "L1" or ln["lengthM"] > 500:
            pm = at(cum[-1] / 2)
            ax.text(pm[0] + 15, pm[1], f"{ln['id']} {ln['lengthM'] / 1000:.1f} km", fontsize=7, color="#500000", zorder=9,
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.75))
        if ln["kind"] == "double":
            for s in np.arange(BLOCK_M, cum[-1] - 1, BLOCK_M):
                p = at(s)
                ax.plot(p[0], p[1], marker="o", color="#ffee00", mec="black", mew=0.4, ms=3.5, zorder=8)
        elif ln["kind"] == "single":
            for s in np.arange(1, ln["passingLoops"] + 1) * cum[-1] / (ln["passingLoops"] + 1):
                p = at(s)
                ax.plot(p[0], p[1], marker="D", color="#ffee00", mec="#500000", ms=7, zorder=8)
    for d in res["districts"]:
        lbl = f"{d['id']} {d['role']}" + (f" + {d['second']}" if d.get("second") else "")
        ax.text(d["at"][0], d["at"][1] - 40, lbl, fontsize=7.5, ha="center", zorder=10,
                bbox=dict(boxstyle="round,pad=0.15", fc="#fffbe6", ec="#808080", alpha=0.85))
        dr = d["door"]
        if dr["kind"] == "station box" and dr.get("at"):
            box(dr["at"], dr["size"], "#404040", "white", 1.2, 11)
            ax.text(dr["at"][0], dr["at"][1] + dr["size"][1] / 2 + 28, dr["id"], fontsize=6.5, ha="center", zorder=11)
    for reg in res["regions"]:
        h = reg["hub"]
        if reg["central"]:
            continue
        box(h["at"], h["size"], "black", "#ffd700", 2.0, 12)
        ax.text(h["at"][0] + h["size"][0] / 2 + 15, h["at"][1] + 40, h["id"], fontsize=8.5, weight="bold", zorder=12,
                bbox=dict(boxstyle="round,pad=0.15", fc="#ffd700", ec="black", alpha=0.9))
    cen = res["central"]
    x0_, x1_, y0_, y1_ = cen["box"]
    box(((x0_ + x1_) / 2, (y0_ + y1_) / 2), (x1_ - x0_, y1_ - y0_), "black", "#ffd700", 2.5, 12)
    if cen.get("reserved"):
        x0_, x1_, y0_, y1_ = cen["reserved"]
        ax.add_patch(plt.Rectangle((x0_, y0_), x1_ - x0_, y1_ - y0_, fill=False, ec="#ffd700", lw=1.5, ls="--", zorder=12))
    ax.text(cen["box"][1] + 20, cen["box"][2] - 30, "HUB (L1)", fontsize=9, weight="bold", zorder=12,
            bbox=dict(boxstyle="round,pad=0.2", fc="#ffd700", ec="black"))
    for j in res["junctions"]:
        ax.plot(j["xy"][0], j["xy"][1], marker="*", ms=15, color="#ff00ff", mec="black", zorder=13)
    for s in mp["sites"]:
        if s["kind"] in ("station", "yard"):
            ax.plot(s["x"], s["y"], marker="o", ms=4.5, color="white", mec="black", zorder=10)
            ax.text(s["x"] + 22, s["y"] + 12, s["id"], fontsize=6, zorder=10)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y1, y0)
    ax.set_aspect("equal")
    ax.set_title("L2 regional network: regions, hub boxes, station boxes and the rail lines (north up; approximate terrain)", fontsize=13)
    extra = [Line2D([0], [0], color="black", lw=1.2, label="the save's rails"),
             Line2D([0], [0], color="#7a0000", lw=4.5, label="double track, L1 (planned)"),
             Line2D([0], [0], color="#c00000", lw=4.5, label="double track, new (one way per track)"),
             Line2D([0], [0], color="#c00000", lw=2.2, label="single track, two-way, formation for two"),
             Line2D([0], [0], color="#c00000", lw=2.0, ls="--", label="reserved: a second way round"),
             Line2D([0], [0], marker="o", color="#ffee00", mec="black", lw=0, ms=5, label="block signals, every 400 m"),
             Line2D([0], [0], marker="D", color="#ffee00", mec="#500000", lw=0, ms=7, label="passing loop"),
             Line2D([0], [0], marker="*", color="#ff00ff", mec="black", lw=0, ms=13, label="junction (path in, block out)"),
             Line2D([0], [0], marker="s", color="black", mec="#ffd700", lw=0, ms=12, label="hub box (reserved plot, design open)"),
             Line2D([0], [0], marker="s", color="#404040", mec="white", lw=0, ms=7, label="station box (a district's door)")]
    h_, _ = ax.get_legend_handles_labels()
    ax.legend(handles=h_ + extra, loc="lower left", fontsize=8, ncol=2, framealpha=0.92)
    ax.set_xlabel("x (m, east)")
    ax.set_ylabel("y (m, south)")
    fig.tight_layout()
    fig.savefig(png, dpi=85)
    plt.close(fig)


def write_md(res, path):
    dmap = {d["id"]: d for d in res["districts"]}
    L = [f"# {res['meta'].get('project') or 'Regional'} plan: {res['meta'].get('title') or ''} (studies/region-plan.py; approximate)", "",
         "| Region | Hub | Districts | Weight | Resources | Power on site |", "|---|---|---|---|---|---|"]
    for reg in res["regions"]:
        h = reg["hub"]
        hs = "HUB (L1)" if reg["central"] else (f"{h['id']}, {h['size'][0]:.0f} x {h['size'][1]:.0f} m at ({h['at'][0]:.0f}, {h['at'][1]:.0f}), floor {h['z']}"
                                                 + (f" ({h['note']})" if h.get("note") else ""))
        ds = ", ".join(i + " " + dmap[i]["role"] for i in reg["districts"])
        L.append(f"| {reg['id']} {reg['name']} | {hs} | {ds} | {reg['weight']} | {', '.join(reg['kinds'])} | {', '.join(reg['power']) or '—'} |")
    L += ["", "| District | Role | Resources (pure/normal/impure) | Centre | Door (box) | Water | Near L1 |", "|---|---|---|---|---|---|---|"]
    for d in res["districts"]:
        rs = ", ".join(f"{k} {v['pure']}/{v['normal']}/{v['impure']}" for k, v in sorted(d["resources"].items(), key=lambda t: -t[1]["w"]))
        dr = d["door"]
        ds = (f"{dr['id']} at ({dr['at'][0]:.0f}, {dr['at'][1]:.0f}), floor {dr['z']}" + (f" ({dr['note']})" if dr.get("note") else "")) if dr.get("at") \
            else (dr["id"] if dr["kind"] == "hub box" else f"{dr['id']}: {dr['kind']}")
        role = d["role"] + (f" + {d['second']}" if d.get("second") else "")
        L.append(f"| {d['id']} | {role} | {rs} | ({d['at'][0]}, {d['at'][1]}) | {ds} | {d['water']['plan']} | {d.get('l1Station') or ''} |")
    L += ["", "Outposts (too small for a door): " + "; ".join(f"{o['role']} at ({o['at'][0]}, {o['at'][1]}), {o['serve']}" for o in res["outposts"]) + ".", ""]
    L += ["| Line | From → to | Role | Track | Length | Steepest | Over water | Loops | Signals block / path | Trains/h each way: planned / capacity |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for l in res["lines"]:
        L.append(f"| {l['id']} | {l['from']} → {l['to']} | {l['role']}{', L1' if l['source'] == 'L1' else ''}{' (save)' if l.get('existing') else ''} | {l['kind']} | "
                 f"{l['lengthM'] / 1000:.2f} km{'' if l.get('routed') else ' (straight x 1.2)'} | {l.get('steepestGrade') or '—'} | "
                 f"{l.get('overWaterM', '—')} | {l['passingLoops']} | {l['signals']['block']} / {l['signals']['path']} | "
                 f"{l['plannedTrainsPerHour']} / {l['capacityTrainsPerHour'] or '—'} |")
    s = res["central"]["siding"]
    L += ["", "Junctions: " + ", ".join(f"{j['at']} ({j['arms']} arms, {j['reserve']})" for j in res["junctions"]) + ".",
          f"Signals in all: {res['signalsTotal']['block']} block, {res['signalsTotal']['path']} path. Network {res['routeKm']} km; "
          f"new track {res['newTrackKm']} km (both tracks of a double line, and the loops).",
          f"The central hub: {s['trainsPerHour']} trains an hour at full build; a siding takes about {s['perSiding']}: {s['sidingsNeeded']} sidings."]
    open(path, "w").write("\n".join(L) + "\n")


def to_viewer(res, Q, G, gd, out, vrun, name):
    """The plan for the viewer's Plans tab (the plan.json of tools/viewer/plans.mjs): the boxes as slabs, every line as a
    link (double, single, reserved), the signals as posts, the flyover plots as outlines, in the stages of Q["stages"]."""
    import time
    r1 = lambda v: round(float(v), 1)
    nm = {k: v["displayName"] for k, v in gd["items"].items()}

    def bom_of(cls, k, into):
        for g in gd["buildings"].get(cls, {}).get("buildCost", []):
            n = nm.get(g["itemClassName"], g["itemClassName"])
            into[n] = into.get(n, 0) + g["amount"] * k
        return into
    zat = lambda x, y: float(G.z(np.array([x]), np.array([y]))[0])
    regs = {r["id"]: r for r in res["regions"]}
    dist = {d["id"]: d for d in res["districts"]}
    region_of = {}
    for r in res["regions"]:
        for i in r["districts"]:
            region_of[dist[i]["door"]["id"]] = r
    stages = [dict(s) for s in Q.get("stages", [])] or [{"id": "S1", "title": "the whole network"}]

    def stage_of_box(bid):
        for s in stages:
            if bid in s.get("boxes", []):
                return s["id"]
        reg = region_of.get(bid)
        for s in stages:
            if reg and reg["name"] in s.get("regions", []):
                return s["id"]
        return stages[-1]["id"]
    pk, groups, gidx, outlines, labels, links = [], [], {}, [], [], []

    def put(pi, key, label, role, size, c, info, color):
        if key not in gidx:
            gidx[key] = len(groups)
            groups.append({"key": key, "label": label, "cat": "plan", "role": role, "part": None, "color": color, "shape": "box",
                           "size": [r1(v) for v in size], "inst": [], "info": [], "pkg": []})
        g = groups[gidx[key]]
        g["inst"] += [r1(c[0]), r1(c[1]), r1(c[2]), 0, 0, 0, 1]
        g["info"].append(info)
        g["pkg"].append(pi)
    # ---- the boxes
    boxes = [(r["hub"], "hubbox", r) for r in res["regions"] if not r["central"]] + \
            [(d["door"], "stationbox", region_of.get(d["door"]["id"])) for d in res["districts"] if d["door"]["kind"] == "station box"]
    for b, kind, reg in boxes:
        w, h = b["size"]
        x, y, z = b["at"][0], b["at"][1], b["z"]
        ds = [i for i in reg["districts"] if dist[i]["door"]["id"] == b["id"]] if reg else []
        who = "; ".join(f"{i} {dist[i]['role']}" + (f" + {dist[i]['second']}" if dist[i].get("second") else "") for i in ds)
        what = (f"hub box of region {reg['id']} {reg['name']}: a reserved {w:.0f} x {h:.0f} m plot with a rail side; what stands in it is chosen when "
                f"the region is built. Door of {who}" if kind == "hubbox" else
                f"station box: a reserved {w:.0f} x {h:.0f} m plot for a dead-end siding, its station, 2 to 4 freight platforms and the docks of {who}")
        pi = len(pk)
        pk.append({"id": b["id"], "kind": "site", "type": kind, "facilityKind": kind, "title": f"{b['id']} {'hub box' if kind == 'hubbox' else 'station box'} ({reg['name'] if reg else ''})",
                   "what": what, "at": [r1(x), r1(y), r1(z)], "footprint": {"x0": r1(x - w / 2), "x1": r1(x + w / 2), "y0": r1(y - h / 2), "y1": r1(y + h / 2), "z": r1(z)},
                   "size": [w, h, 0], "machines": 0, "tiles": 0, "powerMW": 0, "stage": stage_of_box(b["id"]), "facts": {}, "files": {},
                   "bom": {k: math.ceil(v) for k, v in bom_of("Build_RailroadPathSignal_C", 3, bom_of("Build_RailroadBlockSignal_C", 3, {})).items()},
                   "bomSource": "the siding's signals (3 path, 3 block); the box's contents are chosen when its region is built",
                   "fill": {"groundRangeM": b.get("rangeM") or 0, "foundations": 0}})
        put(pi, kind, "Hub box" if kind == "hubbox" else "Station box", "storage" if kind == "hubbox" else "station", (w, h, 2), (x, y, z - 1),
            f"{b['id']} · {what} · floor {z} (approximate ground range {b.get('rangeM')} m)", "#ffd54f" if kind == "hubbox" else "#9fb3c8")
        labels.append({"pkg": pi, "text": f"{b['id']} · " + (f"{reg['id']} {reg['name']}" if kind == "hubbox" else who.split(";")[0]), "at": [r1(x), r1(y), r1(z + 18)]})
    # ---- the lines, their signals, and the flyover plots
    stage_ix = {s["id"]: k for k, s in enumerate(stages)}
    TYPE = {"double": "rail2", "single": "rail1", "reserved": "railres"}
    line_stage = {}
    for ln in res["lines"]:
        if ln["source"] == "L1" and not ln.get("deferred"):
            st = next((s["id"] for s in stages if s.get("source") == "L1"), stages[0]["id"])
        elif ln["role"] == "ring":
            st = next((s["id"] for s in stages if s.get("role") == "ring"), stages[-1]["id"])
        else:
            # A branch can cross a future station to reach a district needed earlier.
            # Schedule the through track with its first user, leaving the siding for later.
            uses = [stage_of_box(bid) for bid in ln["beyond"]]
            uses.extend(s["id"] for s in stages if any(n in s.get("stations", []) for n in (ln["from"], ln["to"])))
            st = min(uses, key=stage_ix.get, default=stages[-1]["id"])
        line_stage[ln["id"]] = st
        L = ln["lengthM"]
        bom = {}
        if ln["kind"] != "reserved" and not ln.get("existing"):
            bom_of("Build_RailroadTrack_C", math.ceil(ln["trackM"] / 12.0), bom)
        bom_of("Build_RailroadBlockSignal_C", ln["signals"]["block"], bom)
        bom_of("Build_RailroadPathSignal_C", ln["signals"]["path"], bom)
        pts = ln["points"]
        a, b = pts[0], pts[-1]
        rt = None
        if ln.get("routed") and len(pts) > 2:
            dz = abs(b[2] - a[2])
            rt = {"lengthM": L, "straightM": ln["straightM"], "grade": round(dz / max(L, 1.0), 3), "steepestGrade": ln.get("steepestGrade") or 0.0,
                  "gradeMax": ln.get("gradeMax", float(Q.get("standard", {}).get("maxGrade", 0.08))),
                  "maxAboveGroundM": ln.get("maxAboveGroundM") or 0.0,
                  **{k: ln[k] for k in ("minClearM", "endStepM") if k in ln},
                  **({"minRadiusM": ln["minRadiusM"]} if ln.get("minRadiusM") else {})}
        track = {"double": f"double track, one way per track: {ln['signals']['block']} block signals (every {BLOCK_M:.0f} m)",
                 "single": f"single track, two-way, formation for two: {ln['signals']['path']} path and {ln['signals']['block']} block signals"
                           + (f", {ln['passingLoops']} passing loops" if ln["passingLoops"] else "") + (f"; double it at {ln['doubleWhen']}" if ln.get("doubleWhen") else ""),
                 "reserved": "a reserved corridor for a second way round (24 m, two tracks): not built"}[ln["kind"]]
        pi = len(pk)
        pk.append({"id": ln["id"], "kind": "link", "type": TYPE[ln["kind"]], "from": ln["from"], "to": ln["to"], "lengthM": L, "stage": st,
                   "title": f"{ln['id']} {ln['from']} - {ln['to']}: {ln['role']}{' (L1)' if ln['source'] == 'L1' else ''}",
                   "what": f"{ln['role']}{', L1' if ln['source'] == 'L1' else ''}: {track}", "tier": track,
                   "existing": bool(ln.get("existing")), "future": ln["kind"] == "reserved",
                   "points": [[r1(v) for v in p[:3]] for p in pts], "bom": {k: math.ceil(v) for k, v in bom.items()},
                   "bomSource": "track (1 per 12 m) and signals, from the game data; turnouts and pillars not counted",
                   "handBuilt": f"{ln['plannedTrainsPerHour']} trains an hour each way planned, room for {ln['capacityTrainsPerHour']}" if ln["capacityTrainsPerHour"] else "",
                   **({"route": rt} if rt else {})})
        links.append({"pkg": pi, "mode": TYPE[ln["kind"]], "a": [r1(v) for v in a[:3]], "b": [r1(v) for v in b[:3]],
                      **({"via": [[r1(v) for v in p[:3]] for p in pts[1:-1]]} if len(pts) > 2 else {}),
                      **({"routed": True} if ln.get("routed") and len(pts) > 2 else {}), **({"existing": True} if ln.get("existing") else {})})
        # signal posts: block signals every BLOCK_M on double track; path signals at each end of a single line
        P2 = np.array([p[:3] for p in pts], float)
        seg = np.hypot(*np.diff(P2[:, :2], axis=0).T)
        cum = np.concatenate([[0], np.cumsum(seg)])

        def at(sx):
            k = min(len(seg) - 1, max(0, int(np.searchsorted(cum, sx) - 1)))
            return P2[k] + (P2[k + 1] - P2[k]) * ((sx - cum[k]) / max(seg[k], 1e-6))
        if ln["kind"] == "double" and len(P2) > 1:
            for sx in np.arange(BLOCK_M, cum[-1] - 1, BLOCK_M):
                p = at(sx)
                z = p[2] if ln.get("routed") else max(p[2], zat(p[0], p[1]))
                put(pi, "sig-block", "Block signal", "tiein", (1.5, 1.5, 6), (p[0], p[1], z + 3), f"{ln['id']} block signals, one on each track, facing its way (every {BLOCK_M:.0f} m)", "#ffee00")
        elif ln["kind"] == "single" and len(P2) > 1:
            for sx in (min(40.0, cum[-1] / 3), max(cum[-1] - 40.0, 2 * cum[-1] / 3)):
                p = at(sx)
                z = p[2] if ln.get("routed") else max(p[2], zat(p[0], p[1]))
                put(pi, "sig-path", "Path signal", "door", (1.5, 1.5, 6), (p[0], p[1], z + 3),
                    f"{ln['id']} section end: a path signal facing into the single track, paired with a block signal facing out", "#e040fb")
    for j in res["junctions"]:
        arms = [l for l in res["lines"] if l["kind"] != "reserved" and j["at"] in (l["from"], l["to"])]
        jst = max((line_stage[l["id"]] for l in arms), key=lambda s: stage_ix.get(s, 0))
        pi = next(k for k, p in enumerate(pk) if p["kind"] == "link" and p["id"] == arms[-1]["id"])
        z = zat(*j["xy"])
        for k, v in bom_of("Build_RailroadPathSignal_C", j["signals"]["path"], bom_of("Build_RailroadBlockSignal_C", j["signals"]["block"], {})).items():
            pk[pi]["bom"][k] = pk[pi]["bom"].get(k, 0) + math.ceil(v)
        put(pi, "sig-junction", "Junction signals", "door", (3, 3, 8), (j["xy"][0], j["xy"][1], z + 4),
            f"junction at {j['at']}: {j['arms']} arms, {j['signals']['path']} path signals in, {j['signals']['block']} block signals out (160 m past the last switch) · stage {jst}", "#e040fb")
        if j["reserve"] != "flat":
            w, h = JUNCTION_BOX
            x, y = j["xy"]
            pts = [[x - w / 2, y - h / 2], [x + w / 2, y - h / 2], [x + w / 2, y + h / 2], [x - w / 2, y + h / 2], [x - w / 2, y - h / 2]]
            outlines.append({"pkg": pi, "reserved": True, "label": f"flyover plot at {j['at']}, {w:.0f} x {h:.0f} m: keep free",
                             "pts": [[r1(p[0]), r1(p[1]), r1(zat(*p) + 1.5)] for p in pts]})
    # ---- stages
    for s in stages:
        ids = [p["id"] for p in pk if p["stage"] == s["id"]]
        s_l = [l for l in res["lines"] if line_stage[l["id"]] == s["id"]]
        bom = {}
        for p in pk:
            if p["stage"] == s["id"]:
                for k, v in p["bom"].items():
                    bom[k] = bom.get(k, 0) + v
        dbl = sum(l["lengthM"] for l in s_l if l["kind"] == "double") / 1000
        sgl = sum(l["lengthM"] for l in s_l if l["kind"] == "single") / 1000
        nb = sum(1 for p in pk if p["stage"] == s["id"] and p["kind"] == "site")
        s.update({"why": s.get("why") or s["title"], "packages": ids, "sites": [p["id"] for p in pk if p["stage"] == s["id"] and p["kind"] == "site"],
                  "delivers": [x for x in (f"{nb} boxes" if nb else "", f"{dbl:.1f} km double track" if dbl else "", f"{sgl:.1f} km single track" if sgl else "",
                                           f"{sum(l['lengthM'] for l in s_l if l['kind'] == 'reserved') / 1000:.1f} km reserved" if any(l["kind"] == "reserved" for l in s_l) else "") if x],
                  "bom": {k: math.ceil(v) for k, v in bom.items()},
                  "power": {"text": f"about {nb} more trains: 25-110 MW each (count about 60 MW a train)", "supplyMW": 0, "demandMW": 60 * nb, "ok": True}})
    cum = {}
    for s in stages:
        for k, v in s["bom"].items():
            cum[k] = cum.get(k, 0) + v
        s["cumulative"] = dict(cum)
        for k in ("boxes", "regions", "stations", "source", "role"):
            s.pop(k, None)
    sites = [p for p in pk if p["kind"] == "site"]
    ext = [min(p["footprint"]["x0"] for p in sites), min(p["footprint"]["y0"] for p in sites), max(p["footprint"]["x1"] for p in sites), max(p["footprint"]["y1"] for p in sites)]
    tot = {k: v for k, v in cum.items()}
    title = f"{Q.get('project', 'L2')} regional network: hub boxes, station boxes and the rail (high level, approximate)"
    plan = {"name": name, "meta": {"name": title, "tier": Q.get("tier", 7), "unlocks": "save", "modes": ["train"], "run": name,
                                  "generated": time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime()), "save": None},
            "summary": {"sites": len(sites), "links": sum(1 for p in pk if p["kind"] == "link"), "powerLines": 0, "machines": 0, "tiles": 0, "handPlaced": 0,
                        "power": {"source": "none", "text": f"Trains draw 25-110 MW each; about {len(sites)} trains at full build: count about 1.5 GW (docs/23)"},
                        "gatesPass": None, "gates": {}},
            "packages": pk, "stages": stages,
            "bom": {"total": {k: math.ceil(v) for k, v in sorted(tot.items(), key=lambda t: -t[1])}, "items": len(tot),
                    "note": "track (one piece per 12 m) and the signals of the lines, junctions and box sidings; the boxes' contents, turnouts and pillars are not counted"},
            "checks": {"ok": True, "basis": "tier 7 with Railway Signalling (docs/21)", "notMakeable": []},
            "siteDrawings": ["region-map.png"], "library": None,
            "extent": [r1(v) for v in ext], "center": [r1((ext[0] + ext[2]) / 2), r1((ext[1] + ext[3]) / 2), r1(sum(p["at"][2] for p in sites) / len(sites))],
            "geometry": {"groups": [{**g, "n": len(g["info"])} for g in groups], "lines": {}, "outlines": outlines, "labels": labels, "links": links,
                         "tiles": [], "markers": []}}
    publisher = os.path.join(HERE, "..", "..", "viewer", "publish-plan.mjs")
    subprocess.run(["node", publisher, out, vrun], input=json.dumps(plan), text=True, check=True)


if __name__ == "__main__":
    main()
