"""Build materials of a layout model (layout.py or facility.py JSON), estimated from its tiles without writing blueprints.
Pieces are counted the way tile-bp.mjs builds them and costed the way bom.mjs does: game build cost per piece, belts and lifts
per 2 m. Ground fill (optional): 8 x 8 x 4 m foundations under the slab, down to a sloping ground plane, with the slab at
the highest ground point. The game does not need it (foundations need no support), so it only counts with solid_fill. One number to compare designs: raw-resource units, every item
reduced to raw resources by its standard recipe and weighted by scarcity (as solve.py: iron ore = 1).

Usage: python3 -I buildcost.py <sf-game-data.json> <layout.json> [--ground gx,gy] [--solid-fill]   (gx, gy: ground slope in m per m, east and north)
"""
import json, math, os, sys
from functools import lru_cache

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)   # solve.py (scarcity weights) sits next to this file
WALL = {"concrete": "Build_Wall_Concrete_8x4_C", "window": "Build_Wall_Concrete_8x4_Window_01_C", "door": "Build_Wall_Concrete_Gate_8x4_C", "band": "Build_SteelWall_8x1_C"}
NODE = {"splitter": "Build_ConveyorAttachmentSplitter_C", "merger": "Build_ConveyorAttachmentMerger_C"}
SLAB = "Build_Foundation_Concrete_8x1_C"
FILL = "Build_Foundation_8x4_01_C"


PIPE = {"Mk1": "Build_Pipeline_C", "Mk2": "Build_PipelineMK2_C"}
FLUID_NODE = {"junction": "Build_PipelineJunction_Cross_C", "valve": "Build_Valve_C", "buffer": "Build_PipeStorageTank_C"}


def pipe_tier(t):
    return "Mk2" if "2" in str(t or "") else "Mk1"


def node_class(fn, storage=None):
    """The class of a fluid node without one: a pump by its tier, a buffer from the unlocks (the Industrial Fluid Buffer when the
    basis has it, as tile-bp writes it), junctions and valves by kind."""
    if fn.get("class"):
        return fn["class"]
    if fn["kind"] == "pump":
        return "Build_PipelinePumpMk2_C" if pipe_tier(fn.get("tier")) == "Mk2" else "Build_PipelinePump_C"
    if fn["kind"] == "buffer":
        return "Build_IndustrialTank_C" if "Build_IndustrialTank_C" in (storage or ()) else FLUID_NODE["buffer"]
    return FLUID_NODE.get(fn["kind"])


def pieces(lay, storage=None):
    """Count of every build piece (class -> n) and belt / lift metres per tier, from the tiles (what the blueprints hold)
    plus the machines placed by hand. Pipes count as bom.mjs prices them: each pipe piece (one per tile part) costs its
    build cost x max(1, round(length / 4 m)); fluid nodes (junctions, pumps, valves, buffers) are pieces of their class
    (storage: the basis's storage classes, for the buffer)."""
    n, belt, lift = {}, {}, {}
    inc = lambda k, v=1: n.__setitem__(k, n.get(k, 0) + v)
    for t in lay["tiles"]:
        inc(SLAB, len(t.get("slab", [])))
        for w in t.get("walls", []):
            if w["kind"] != "opening":
                inc(WALL.get(w["kind"], WALL["concrete"]))
        inc("Build_PillarBase_C", len(t.get("columns", [])))
        for m in t.get("machines", []) + t.get("handPlaced", []):
            inc(m["class"])
        for nd in t.get("nodes", []):
            if nd["kind"] in NODE:
                inc("Build_ConveyorAttachmentSplitterSmart_C" if nd.get("smart") else NODE[nd["kind"]])
        for b in t.get("belts", []):
            pts = b["points"]
            for p, q in zip(pts, pts[1:]):
                dz = abs((q[2] if len(q) > 2 else 0) - (p[2] if len(p) > 2 else 0))
                dh = math.hypot(q[0] - p[0], q[1] - p[1])
                tier = b.get("tier") or "Mk1"
                if dh > 1e-6:
                    belt[tier] = belt.get(tier, 0) + dh
                elif dz > 1e-6:
                    lift[tier] = lift.get(tier, 0) + dz
        for l in t.get("lifts", []) + t.get("risers", []):
            tier = l.get("tier") or "Mk1"
            lift[tier] = lift.get(tier, 0) + abs(l["z1"] - l["z0"])
        for q in t.get("pipes", []):
            if q.get("handRouted"):
                continue
            pts = q.get("points") or []
            L = sum(math.dist(list(a[:3]) + [0.0] * (3 - len(a[:3])), list(b[:3]) + [0.0] * (3 - len(b[:3]))) for a, b in zip(pts, pts[1:]))
            if L > 1e-6:
                inc(PIPE[pipe_tier(q.get("tier"))], max(1, round(L / 4)))
        for fn in t.get("fluidNodes", []):
            cls = node_class(fn, storage)
            if cls:
                inc(cls)
        inc("Build_FoundationPassthrough_Lift_C", len(t.get("passthroughs", [])))
        inc("Build_PowerPoleMk1_C", len(t.get("poles", [])))
        inc("Build_PowerLine_C", len(t.get("powerLines", [])))
        inc("Build_StandaloneWidgetSign_SmallVeryWide_C", len(t.get("signs", [])))
        inc("Build_CatwalkStairs_C", len(t.get("flights", [])))
        inc("Build_CatwalkT_C", sum(round((l["x1"] - l["x0"]) / 4) for l in t.get("landings", [])))
    return {k: v for k, v in n.items() if v}, belt, lift


def fill_foundations(L, W, ground):
    """8 x 8 x 4 m foundations to level an L x W slab on a ground plane z = gx*x + gy*y (slab at the highest corner)."""
    gx, gy = ground or (0.0, 0.0)
    cells = [(gx * (i * 8 + 4) + gy * (j * 8 + 4)) for i in range(int(math.ceil(L / 8))) for j in range(int(math.ceil(W / 8)))]
    top = max(gx * x + gy * y for x in (0, L) for y in (0, W))
    return sum(math.ceil(max(0.0, top - z - 0.5) / 4) for z in cells)


def items(lay, gd, ground=None, solid_fill=False, storage=None):
    """Build materials (item class -> amount), split into shell (foundations, walls, roof, stairs), process (machines, belts,
    lifts, splitters, power) and fill (levelling foundations)."""
    B = gd["buildings"]
    cnt, belt, lift = pieces(lay, storage)
    out = {"shell": {}, "process": {}, "fill": {}}
    add = (lambda part, cls, k: [out[part].__setitem__(c["itemClassName"], out[part].get(c["itemClassName"], 0) + c["amount"] * k) for c in B.get(cls, {}).get("buildCost", [])])
    shell = ("Foundation", "Wall", "Pillar", "Catwalk", "Sign")
    for cls, k in cnt.items():
        add("shell" if any(s in cls for s in shell) else "process", cls, k)
    for tier, m in belt.items():
        add("process", f"Build_ConveyorBelt{tier}_C", m / 2)
    for tier, m in lift.items():
        add("process", f"Build_ConveyorLift{tier}_C", m / 2)
    b = lay["building"]
    nf = fill_foundations(b["length"], b["width"], ground) if ground else 0
    if solid_fill:
        add("fill", FILL, nf)
    return out, {"pieces": cnt, "beltM": round(sum(belt.values())), "liftM": round(sum(lift.values())), "fillFoundations": nf}


def raw_weights(gd):
    """Raw-resource units per item: standard recipe, scarcity-weighted raw resources (iron ore = 1)."""
    from solve import WORLD_MAX   # scarcity table (solve.py); imported here so layout-only users do not need scipy
    w0 = {k: WORLD_MAX["Desc_OreIron_C"] / v for k, v in WORLD_MAX.items()}
    by_product = {}
    for rk, r in gd["recipes"].items():
        if r.get("isAlternate") or r.get("inBuildGun") or not r.get("producedInClasses"):
            continue
        for p in r["products"]:
            by_product.setdefault(p["itemClassName"], r)

    @lru_cache(maxsize=None)
    def raw(item, depth=0):
        if item in w0:
            return w0[item]
        if item in gd.get("resources", {}) or depth > 12 or item not in by_product:
            return 0.0
        r = by_product[item]
        out = next(p["amount"] for p in r["products"] if p["itemClassName"] == item)
        return sum(i["amount"] * raw(i["itemClassName"], depth + 1) for i in r["ingredients"]) / out
    return raw


def summary(lay, gd, ground=None, raw=None, solid_fill=False, storage=None):
    raw = raw or raw_weights(gd)
    parts, info = items(lay, gd, ground, solid_fill, storage)
    name = lambda c: gd["items"].get(c, {}).get("displayName", c)
    units = {p: round(sum(v * raw(c) for c, v in m.items()), 1) for p, m in parts.items()}
    total = {}
    for m in parts.values():
        for c, v in m.items():
            total[name(c)] = total.get(name(c), 0) + v
    return {"items": {k: math.ceil(v - 1e-9) for k, v in sorted(total.items(), key=lambda kv: -kv[1])},
            "byPart": {p: {name(c): math.ceil(v - 1e-9) for c, v in sorted(m.items(), key=lambda kv: -kv[1])} for p, m in parts.items()},
            "rawUnits": units, "rawUnitsTotal": round(sum(units.values()), 1), **info}


if __name__ == "__main__":
    a = sys.argv[1:]
    g = tuple(map(float, a[a.index("--ground") + 1].split(","))) if "--ground" in a else None
    gd = json.load(open(a[0]))["gameData"]
    s = summary(json.load(open(a[1])), gd, g, solid_fill="--solid-fill" in a)
    s.pop("pieces")
    print(json.dumps(s, indent=1))
