"""Site plan: real footprints of every site in world coordinates, overlap / clearance / node checks, and a resolver.
Usage: python3 -I siteplan.py <sf-game-data.json> <outdir> [--clearance 16]     (outdir holds masterplan.json, facilities/, production/)
Writes <outdir>/siteplan.json: one world rectangle per site, the checks ("G0 site plan"), and suggested centres.

Anchors (world metres, game convention: x east, y SOUTH):
  - power, storage and production sites: the master-plan site point is the slab CENTRE;
  - outposts: the site point is the node centroid; the slab is placed by facility.origin (its SW corner);
  - a layout whose meta.facility.origin says "anchored": true (a block placed by its own nodes, WP4) keeps that origin too;
  - a hub module (facility.worldPad): its whole pad as built (building, rail apron, truck court and roads).
Every model carries meta.facility.origin = {worldX, worldY}: the world position of its local origin (slab SW corner),
so local x = world x - worldX and local y = worldY - world y.
A production site without a layout yet (base.py --skip-production, or a plant that waits for the block route) gets the
master plan's estimated footprint (site.footprint) around its site point. Nodes a site mines itself (its "nodes": an
outpost's, or a factory's own localNodes) are never 'covered'. Sites the base fixes ("fixed": a position given in
base.json) are never moved by resolve().
"""
import json, math, os, sys

ROAD = 16.0          # clear road between slabs
NODE_R = 10.0        # keep slabs this far from any resource node they do not mine


def opt(argv, k, d):
    return argv[argv.index(k) + 1] if k in argv else d


def model_path(out, s):
    sub = "production" if s["kind"] == "production" else "facilities"
    p = os.path.join(out, sub, s["id"], "layout.json")
    return p if os.path.exists(p) else None


def origin_of(s, L, W, model=None):
    """World position of the slab SW corner (local origin)."""
    o = None
    if model:
        o = model.get("meta", {}).get("facility", {}).get("origin") or model.get("facility", {}).get("origin")
    if o:
        return o["worldX"], o["worldY"]
    return s["x"] - L / 2, s["y"] + W / 2


def footprints(out, mp):
    fps = []
    for s in mp["sites"]:
        p = model_path(out, s)
        est = None
        if p:
            m = json.load(open(p))
            b = m["stats"]["building"]
            L, W = b["lengthM"], b["widthM"]
            # centre-anchored sites follow the current site point (a stored origin may be from an earlier pass); outposts
            # (and node-anchored blocks) are placed by their nodes, so their stored origin is authoritative
            o = (m.get("meta", {}).get("facility", {}) or {}).get("origin") or {}
            wx, wy = origin_of(s, L, W, m if s["kind"] == "outpost" or o.get("anchored") else None)
        elif s["kind"] in ("production", "yard") and (s.get("footprint") or {}).get("lengthM"):
            est = s["footprint"]   # no layout yet: the master plan's estimate, centred on the site point
            L, W = float(est["lengthM"]), float(est["widthM"])
            wx, wy = origin_of(s, L, W)
        else:
            continue
        pad = (m.get("facility") or {}).get("worldPad") if p else None
        if pad:   # a hub module: the whole pad as built (building, aprons, truck court, roads), not just the building
            wx, wy, L, W = pad["x0"], pad["y1"], pad["x1"] - pad["x0"], pad["y1"] - pad["y0"]
        fps.append({"id": s["id"], "kind": s["kind"], "x0": wx, "x1": wx + L, "y0": wy - W, "y1": wy, "L": L, "W": W,
                    "cx": s["x"], "cy": s["y"], "z": s["z"], "nodes": [n["id"] for n in s.get("nodes", [])],
                    **({"fixed": True} if s.get("fixed") else {}), **({"estimated": True} if est else {})})
    return fps


def region_nodes(gd_all, mp):
    """All resource nodes (any kind) near the base, in world metres."""
    xs = [s["x"] for s in mp["sites"]]; ys = [s["y"] for s in mp["sites"]]
    x0, x1, y0, y1 = min(xs) - 600, max(xs) + 600, min(ys) - 600, max(ys) + 600
    return [{"id": n["id"], "x": n["x"] / 100, "y": n["y"] / 100, "item": n.get("resourceClass")}
            for n in gd_all["resourceNodes"] if x0 <= n["x"] / 100 <= x1 and y0 <= n["y"] / 100 <= y1]


def overlap(a, b, gap=0.0):
    return min(a["x1"], b["x1"]) - max(a["x0"], b["x0"]) + gap, min(a["y1"], b["y1"]) - max(a["y0"], b["y0"]) + gap


def check(fps, nodes, clearance=ROAD):
    fails, warns = [], []
    for i, a in enumerate(fps):
        for b in fps[i + 1:]:
            ox, oy = overlap(a, b)
            if ox > 1e-6 and oy > 1e-6:
                fails.append(f"site overlap: {a['id']} x {b['id']} ({ox:.1f} x {oy:.1f} m)")
            else:
                gx, gy = overlap(a, b, clearance)
                if gx > 1e-6 and gy > 1e-6:
                    warns.append(f"site clearance: {a['id']} / {b['id']} closer than the {clearance:g} m road")
    for f in fps:
        for n in nodes:
            if n["id"] in f["nodes"]:
                continue
            if f["x0"] - NODE_R < n["x"] < f["x1"] + NODE_R and f["y0"] - NODE_R < n["y"] < f["y1"] + NODE_R:
                (warns if f["kind"] == "outpost" else fails).append(f"site {f['id']} covers resource node {n['id']} ({n['item']})")
    return {"pass": not fails, "failed": fails, "warnings": warns}


def resolve(fps, nodes, fixed, order, clearance=ROAD):
    """Move each movable site (in `order`) to the nearest spot, on a spiral around its planned centre, where its slab
    keeps the road clearance to every placed slab and does not cover a node it does not mine. Returns {id: [x, y]}."""
    fixed = set(fixed) | {f["id"] for f in fps if f.get("fixed")}
    placed = [f for f in fps if f["id"] in fixed]
    by = {f["id"]: f for f in fps}
    moves = {}

    def ok(r):
        if any(min(r["x1"], p["x1"]) - max(r["x0"], p["x0"]) + clearance > 1e-6 and
               min(r["y1"], p["y1"]) - max(r["y0"], p["y0"]) + clearance > 1e-6 for p in placed):
            return False
        return not any(r["x0"] - NODE_R < n["x"] < r["x1"] + NODE_R and r["y0"] - NODE_R < n["y"] < r["y1"] + NODE_R
                       for n in nodes if n["id"] not in r["nodes"])
    for sid in order:
        f = by.get(sid)
        if not f or sid in fixed:
            continue
        best = None
        for k in range(0, 120):
            rad = 8.0 * k
            na = 1 if k == 0 else max(16, int(2 * math.pi * rad / 16))
            for j in range(na):
                a = 2 * math.pi * j / na
                cx, cy = f["cx"] + rad * math.cos(a), f["cy"] + rad * math.sin(a)
                r = dict(f, cx=cx, cy=cy, x0=cx - f["L"] / 2, x1=cx + f["L"] / 2, y0=cy - f["W"] / 2, y1=cy + f["W"] / 2)
                if ok(r):
                    best = r; break
            if best:
                break
        if not best:
            continue
        placed.append(best)
        if abs(best["cx"] - f["cx"]) > 1e-6 or abs(best["cy"] - f["cy"]) > 1e-6:
            moves[sid] = [round(best["cx"], 1), round(best["cy"], 1), f["z"]]
    return moves


def run(gd_all, out, clearance=ROAD, vdir=None):
    mp = json.load(open(os.path.join(out, "masterplan.json")))
    fps = footprints(out, mp)
    nodes = region_nodes(gd_all, mp)
    g = check(fps, nodes, clearance)
    # on the ground and clear of the save (brownfield, principle 11): with a viewer run, every slab is checked against the
    # approximate terrain (not buried) and the save's buildings (none under it)
    if vdir and os.path.exists(os.path.join(vdir, "terrain.json")):
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import ground as GR
        G = GR.Ground(vdir)
        for f in fps:
            if f["kind"] in ("source", "station"):
                continue
            fl, wa, st = GR.site_checks(G, f)
            g["failed"] += fl; g["warnings"] += wa; f["ground"] = st
        g["pass"] = not g["failed"]
        g["terrain"] = "approximate (viewer run terrain.json); existing buildings from world.json"
    res = {"anchor": "power/storage/production: site point = slab centre; outposts: facility.origin = slab SW corner",
           "coords": "world metres, x east, y south (game convention)", "clearanceM": clearance,
           "sites": fps, "gates": {"G0 site plan": g}}
    json.dump(res, open(os.path.join(out, "siteplan.json"), "w"), indent=1)
    return mp, fps, nodes, g


if __name__ == "__main__":
    gd_all = json.load(open(sys.argv[1]))
    _, _, _, g = run(gd_all, sys.argv[2], float(opt(sys.argv, "--clearance", str(ROAD))), vdir=opt(sys.argv, "--viewer", None))
    print(json.dumps(g, indent=1))
