"""Master plan (docs/12): which nodes feed which site, the central storage hub, the power plant, and the transport mode of
every link, solved as one mixed-integer program with HiGHS.
Usage: python3 -I masterplan.py <sf-game-data.json> <base.json> <outdir> [--unlocks <unlocks.json>] [--existing <viewer-run-dir>]
--unlocks: the save's unlock basis (save-info.mjs --unlocks; base.py writes <outdir>/unlocks.json): only what the save has
bought is planned (techlevel.unlocked(..., bought=...)); without it the basis is base.json's tier and named MAM research.
--existing: a viewer run (tools/viewer/extract.mjs); its world.json says which resource nodes the save already mines
(nodes[].used). With base.json "existing": {"usedNodes": "exclude"} those nodes are not planned (base.py passes the
--viewer or --terrain run).
Writes <outdir>/masterplan.json, <outdir>/masterplan.md and <outdir>/plans/<factory>.json (solve.py plans at the final rates).

base.json (all positions in game world metres = game cm / 100; the game's world Y runs south). Every key below the first
block is optional; a file without them plans as before (hub, coal power plant, one product per factory):
  { "name": "Base-1", "tier": 6, "mam": "none", "alternates": "none",
    "hub": [x, y, z] | "auto" | "none",  "region": { "center": [x, y], "radiusM": 1500 },
    "targets": [ { "item": "Heavy Modular Frame", "rate": 1.5 | "max" } ],   delivered into the hub (or, with "hub": "none",
                                                                             at the output dock of the factory that makes it)
    "factories": [ { "id": "F-HMF", "item": "Heavy Modular Frame", "buy": ["Steel Pipe"], "at": [x, y, z] } ],   optional
    "power": { "generator": "auto", "site": [x, y, z] | "auto", "marginPct": 15, "waterConfirmed": false },
    "topology": "hub" | "mixed" | "direct",   "modes": ["belt", "truck", "train", "drone"],   (default: everything unlocked)
    "minLinkM": { "truck": 600, "train": 600, "drone": 300 },   shortest link a vehicle mode may serve (vehicles are not costed)
    "minerClock": 1.0, "rateStep": 0.25, "excludeNodes": [ids],
    "unlocks": "tier" | "save",   "growth": 2 | { "Coal": 3, "*": 2 } }
  "hub": "none" (or "topology": "direct"): no central storage. Outposts feed the factories directly, a factory that buys an
    item takes it straight from the factory that makes it, and every target is delivered at the output dock of its factory.
  factories[] (each key optional):
    "outputs" {item: rate}       more delivered products, at the factory's target rate (solve.py --also; per unit of the
                                 main product when the factory has no numeric target). One balance row and one arc or dock
                                 delivery per product; by-products exported through the dock ("byproducts" item: "dock")
                                 are products too.
    "overflow" [item]            overflow ports at the output dock (spare intermediate products go to storage there)
    "inputs" {item: {"supply": "external", "rate", "stock", "note"}}   filled at the input dock from outside the plan
                                 (solve.py --external): no arc, no hub need; "rate" bounds what the plan may draw
    "byproducts" {item: "reuse" | "dock" | "sink" | "store"}            the outlet of each by-product (solve.py --byproducts)
    "layout" "auto" | "hall" | "block", "blocks" n                     (read by the plant stage, WP4)
    "localNodes" [id]            nodes the block mines itself: no outpost and no link; miner tier and clock by need, cost
                                 = miner + the belt from the node to the plant; their power counts at the factory
    "nodes" {item: [id]}         the only candidate nodes for that item (each pinned node is its own outpost)
    "water" {"source": "extractor" | "auto", "at": [x, y, z], "confirmed": false}   water extractors at the site (water is
                                 never carried between sites): ceil(net / 120) extractors at clock net / (n x 120), a main
                                 from "at" to the site (the cheapest pipe that carries the flow) and a pump when the rise
                                 is over the 10 m source head; without "at" the water is assumed at the site (warning)
  "power": { "source": "grid", "tieIn": [x, y, z], "spareMW": 300, "marginPct": 15, "note": "..." }   power from the
    existing grid: no power plant; (1 + margin) x demand must stay within spareMW (G0 fails otherwise; spareMW is an input,
    not read from the save); power lines run from the tie-in to every site and along the feeders to the outposts.
  "existing": { "usedNodes": "exclude" }   nodes the save already mines (world.json of --existing) are not planned.
  "sources": [ { "id", "at", "items": {item: rate}, "plan", "note" } ]   plants planned elsewhere or in the save: outposts
    that ship made items from their dock.
  "yards": [ { "id", "at", "for", "build": {item: qty}, "windowMin": 120, "inputs": {item: rate}, "ships": {item: rate},
    "via": ["train"] | ["truck"] } ]   (docs/13 principle 5, rail first) a site's station with standard yard modules (YD-1:
    a platform and 4 containers), fed from the hub: its building materials over the window and its running inputs; what
    it ships always goes back to the hub (trains are sized for the larger direction). "via" pins the vehicle modes.
  "truckMaxM": trucks only up to this length (the last mile).   "bufferMin": yard buffers (60).
  "rail": { "network": "trunk", "double": true, "blockM": 400, "reservePlatforms": 4, "existingSites": ["HUB"],
    "stations": [ { "id", "at", "existing": true, "future": false } ] }   the trunk is a tree over every station, today's
    and future ones; only the segments today's stations need are built, the rest are reserved corridors ("future").
    The report gives trains per hour against capacity (block signals: a block plus the longest train per headway).
  With Smart Splitters, a link into or out of the hub with several items is one collector belt (mixed, sorted at the
  hub's terminal), and the hub's train and truck docks are in its terminal T-1, not one dock per item.
  "targets" may be [] when power.exportMW > 0 (a power-only base, WP7).

Sizing by need (docs/13 principle 3): after the flow solve every belt link gets the cheapest unlocked tier that carries
min(flow x growth, top tier); parallel top-tier belts only when the flow itself is above the top tier. Every used node gets
the cheapest unlocked miner with rate x purity >= min(extraction x growth, top miner x purity), at clock
extraction / (rate x purity). Growth (default 2) is room for one more block; it raises tiers, never adds parallel runs.
The model holds this rule exactly: one binary per unlocked tier, each allowed only on its band of flow (flow x growth above
the previous tier's rate, up to its own), plus integer extra top-tier belts above the top tier; so every tier is costed at
the price of the tier the flow will get. The report then assigns the tiers from the final flows with the same rule.

Model (one LP over sites):
  e_n, b_n      extraction and use of every candidate node (one miner per node, rate = miner x purity x clock, capped by the belt)
  rho_f         rate of every factory's main product (block scale = rho_f / its nominal rate); its inputs and its other
                products are rho_f times the per-unit needs and products from solve.py
  f_a,i         flow of item i on arc a; arcs: outpost -> hub, hub -> factory, factory -> hub, hub -> power plant
                ("mixed" adds outpost -> factory and outpost -> power plant; "direct" has no hub: outpost -> factory,
                factory -> factory, outpost -> power plant, and a dock delivery d_f,i per product at the factory)
  per arc and mode: belts (integer, one item per belt), trucks (integer, 48 slots per round trip), trains (integer cars,
                32 slots each, one train per route), drones (integer, 9 slots); stations at both ends when used
  w_f           water extractors at each factory that needs water (120 m3/min each)
  g, w          generators and water extractors; power supply >= (1 + margin) x (factories + miners + extractors + stations)
                (grid power: (1 + margin) x demand - overload <= spareMW, the overload priced so high that it is only used
                when nothing else fits; G0 fails on any overload)
Objective: total construction cost in raw-resource units (each construction item costed through its standard recipe tree).
A "max" target first maximises its rate (stage 1), rounds it down to rateStep, then minimises cost (stage 2).
"""
import json, math, os, subprocess, sys
from collections import defaultdict
import numpy as np
from scipy.optimize import milp, LinearConstraint, Bounds
from scipy.sparse import lil_matrix

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from techlevel import unlocked, load_unlocks, tier_for, BELTS, TIER_RANK  # noqa: E402
import fluid as FL  # noqa: E402

PURITY = {"impure": 0.5, "normal": 1.0, "pure": 2.0}
TRUCK = {"slots": 48, "speed": 12.5, "dockS": 8.0, "detour": 1.3, "util": 0.9}
TRAIN = {"slots": 32, "speed": 25.0, "dockS": 27.08, "accelMin": 1.0, "detour": 1.2, "util": 0.9, "maxCars": 8, "locoMW": 70.0, "platformDuty": 0.25}
DRONE = {"slots": 9, "speed": 70.0, "dockS": 20.0, "util": 0.9, "max": 10}
BELT_DETOUR, POLE_EVERY = 1.15, 24.0
CLUSTER_M = 150.0
GROWTH_DEFAULT = 2.0   # room for one more block between sites and at the miners
WATER = "Desc_Water_C"
WATER_RATE, WATER_MW, SOURCE_HEAD = 120.0, 20.0, 10.0   # water extractor m3/min and MW at 100 %; a source pushes 10 m of head
POWER_SPAN = 90.0      # one Power Pole Mk.1 and one power line per 90 m (estimate, as project.mjs)
OVERLOAD_COST = 1e6    # raw units per MW above the grid's spare capacity: only when nothing else fits (G0 then fails)


def opt(argv, k, d):
    return argv[argv.index(k) + 1] if k in argv else d


def mam_arg(m):
    """base.json "mam" may be a list of research names or a string ("all", "none", "a,b")."""
    if isinstance(m, (list, tuple)):
        return ",".join(m) or "none"
    return m or "none"


class Model:
    def __init__(self):
        self.lb, self.ub, self.c, self.integ, self.names = [], [], [], [], []
        self.rows = []   # (coefs dict, lo, hi)

    def var(self, name, lo=0.0, hi=np.inf, cost=0.0, integer=False):
        self.names.append(name); self.lb.append(lo); self.ub.append(hi); self.c.append(cost); self.integ.append(1 if integer else 0)
        return len(self.names) - 1

    def add(self, coefs, lo=-np.inf, hi=np.inf):
        self.rows.append((coefs, lo, hi))

    def solve(self, c=None, extra=(), time_limit=120):
        rows = self.rows + list(extra)
        A = lil_matrix((len(rows), len(self.names)))
        lo, hi = np.zeros(len(rows)), np.zeros(len(rows))
        for k, (co, a, b) in enumerate(rows):
            for j, v in co.items():
                A[k, j] += v
            lo[k], hi[k] = a, b
        return milp(np.array(self.c if c is None else c, float), constraints=[LinearConstraint(A.tocsr(), lo, hi)],
                    integrality=np.array(self.integ), bounds=Bounds(np.array(self.lb), np.array(self.ub)),
                    options={"time_limit": time_limit, "mip_rel_gap": 1e-3})


def load_biomes(gdfile):
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(gdfile))), "biomes.json")
    return json.load(open(p))["biomes"] if os.path.exists(p) else []


def biome_at(biomes, x, y):
    """Biome name at world metres (x, y): point-in-polygon on the bundled biome map (cm)."""
    X, Y = x * 100, y * 100
    for b in biomes:
        for poly in b["polygons"]:
            inside = False
            for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
                if (y1 > Y) != (y2 > Y) and X < (x2 - x1) * (Y - y1) / (y2 - y1) + x1:
                    inside = not inside
            if inside:
                return b["name"].replace("\r\n", " ").replace("\r", " ").replace("\n", " ").title()
    return None


def dist(a, b):
    return math.dist(a[:2], b[:2])


def main(argv):
    gdfile, basefile, outdir = argv[1], argv[2], argv[3]
    os.makedirs(os.path.join(outdir, "plans"), exist_ok=True)
    D = json.load(open(gdfile)); gd = D["gameData"]
    base = json.load(open(basefile))
    tier = int(base.get("tier", 9))
    mam = mam_arg(base.get("mam", "none"))
    ufile = opt(argv, "--unlocks", None)
    if base.get("unlocks", "tier") == "save" and not ufile:
        print(json.dumps({"error": "base.json asks for the save's unlocks (\"unlocks\": \"save\"): run it through base.py --save, or pass --unlocks"})); sys.exit(1)
    if ufile:   # basis 'save': what the save has bought; tier, MAM and alternates come from it
        tl = unlocked(gd, tier, bought=load_unlocks(ufile))
        if tl["tier"] != tier and "tier" in base:
            print(f"note: base.json tier {tier}; the save's highest milestone is tier {tl['tier']} (used)", file=sys.stderr)
        tier = tl["tier"]
    else:
        tl = unlocked(gd, tier, mam, base.get("alternates", "none"))
    basis = tl["basis"]
    at_basis = "in the save's unlocks" if basis == "save" else f"at tier {tier}"
    gcfg = base.get("growth", GROWTH_DEFAULT)

    def growth(i):
        """Growth factor of item class i (base.json growth: a number, or {display name: factor, "*": default})."""
        if isinstance(gcfg, dict):
            g = gcfg.get(name(i), gcfg.get(i, gcfg.get("*", GROWTH_DEFAULT)))
        else:
            g = gcfg
        return max(1.0, float(g))
    items = {**gd.get("resources", {}), **gd["items"]}
    name = lambda k: items.get(k, {}).get("displayName", k)
    by_name = {v.get("displayName", "").lower(): k for k, v in items.items()}
    stack = lambda k: items.get(k, {}).get("stackSize") or 100
    is_fluid = lambda k: (items.get(k, {}).get("form") or "solid") != "solid"
    issues, warnings = [], []

    # --- construction cost in raw units (standard recipe tree, tier-unlocked recipes preferred) ---
    raws = {k for k, v in items.items() if v.get("isResource")}
    rec_of = {}
    for k, r in gd["recipes"].items():
        if r.get("isAlternate") or not r.get("products") or not r.get("producedInClasses"):
            continue
        p = r["products"][0]["itemClassName"]
        if any(c.startswith("Build_") and c in gd["buildings"] for c in r["producedInClasses"]):
            if p not in rec_of or (k in tl["recipes"] and rec_of[p][0] not in tl["recipes"]):
                rec_of[p] = (k, r)
    memo = {}

    def rawcost(i, depth=0):
        if i in memo:
            return memo[i]
        if i in raws:
            v = 0.0 if i == "Desc_Water_C" else 1.0
        elif i in rec_of and depth < 25:
            memo[i] = 10.0   # cycle guard
            r = rec_of[i][1]
            v = sum(g["amount"] * rawcost(g["itemClassName"], depth + 1) for g in r["ingredients"]) / r["products"][0]["amount"]
        else:
            v = 10.0
        memo[i] = v
        return v

    def bcost(cls, k=1.0):
        return k * sum(g["amount"] * rawcost(g["itemClassName"]) for g in gd["buildings"].get(cls, {}).get("buildCost", []))

    def bom_of(cls, k=1.0, into=None):
        into = {} if into is None else into
        for g in gd["buildings"].get(cls, {}).get("buildCost", []):
            into[name(g["itemClassName"])] = into.get(name(g["itemClassName"]), 0) + g["amount"] * k
        return into

    belt = tl["belt"]
    if not belt:
        print(json.dumps({"error": "no belts unlocked"})); sys.exit(1)
    belt_rate = belt["rate"]   # the top unlocked tier
    belt_tiers = [{**b, "perM": bcost(b["class"]) / 2.0 + bcost("Build_ConveyorPole_C") / POLE_EVERY} for b in tl["belts"]]   # cheapest first
    # the model costs a tier at no less than any tier below it: in raw units an Mk5 belt (Alclad) is cheaper than Mk3 or
    # Mk4, and the MILP would otherwise inflate flows into the Mk5 band. The bill of materials uses the real classes.
    for k in range(1, len(belt_tiers)):
        belt_tiers[k]["perM"] = max(belt_tiers[k]["perM"], belt_tiers[k - 1]["perM"])
    cheap_per_m = min(b["perM"] for b in belt_tiers)

    def belt_by_need(flow, g):
        """Tier and count of one belt link: the cheapest tier carrying min(flow x growth, top); ceil(flow / top) top-tier
        belts only when the flow itself is above the top tier."""
        t = tier_for(belt_tiers, min(flow * g, belt_rate))
        n = max(1, math.ceil(flow / belt_rate - 1e-9)) if flow > belt_rate + 1e-6 else 1
        return (t if n == 1 else belt_tiers[-1]), n
    miner_tiers = [dict(m) for m in tl["miners"]]
    for k, m in enumerate(miner_tiers):   # monotone build cost, as for the belts
        m["cost"] = max([bcost(m["class"])] + [miner_tiers[j]["cost"] for j in range(k)])

    def miner_by_need(e, purity, g, c=None):
        """Cheapest unlocked miner (or oil extractor for item c) with rate x purity >= min(e x growth, top x purity);
        clock = e / (rate x purity)."""
        tiers = ext_tiers(c) if c else miner_tiers
        p = PURITY[purity]
        top = tiers[-1]["rate"] * p
        m = tier_for(tiers, min(e * g, top) / p)
        return m, (e / (m["rate"] * p) if e > 0 else 0.0)
    # pipes between sites (fluids never go on belts or vehicles here): tier by need, as the belts; supports every 24 m
    pipe_tiers = [{**pt, "perM": bcost(pt["class"]) / 2.0 + bcost("Build_PipelineSupport_C") / POLE_EVERY} for pt in tl["pipes"]]
    for k in range(1, len(pipe_tiers)):
        pipe_tiers[k]["perM"] = max(pipe_tiers[k]["perM"], pipe_tiers[k - 1]["perM"])
    pipe_rate = pipe_tiers[-1]["rate"] if pipe_tiers else 0.0
    OIL_X = "Build_OilPump_C"

    def ext_tiers(c):
        """Extractor tiers of item c: the Oil Extractor for crude oil, the unlocked miners for solids (none otherwise)."""
        if is_fluid(c):
            if c == "Desc_LiquidOil_C" and OIL_X in tl["buildings"]:
                return [{"tier": "Oil Extractor", "class": OIL_X, "rate": float(gd["buildings"][OIL_X].get("extractionRatePerMin") or 120.0), "cost": bcost(OIL_X)}]
            return []
        return miner_tiers

    def carrier(c):
        """Collector and link carrier of item c: (tiers, top rate) of pipes for fluids, of belts for solids."""
        return (pipe_tiers, pipe_rate) if is_fluid(c) else (belt_tiers, belt_rate)

    def node_cap(c, purity):
        xt = ext_tiers(c)
        top = (xt[-1]["rate"] if is_fluid(c) else miner["rate"]) if xt else 0.0
        return min(top * PURITY[purity] * clock, carrier(c)[1])
    sort_ok = "Build_ConveyorAttachmentSplitterSmart_C" in tl["buildings"]
    truck_fuel = 15.0   # coal/min per truck: 75 MW of fuel energy (wiki), at 300 MJ per coal
    miner = tl["miner"]
    clock = float(base.get("minerClock", 1.0))
    modes_ok = {m for m, ok in tl["modes"].items() if ok}
    modes = [m for m in base.get("modes", ["belt", "truck", "train", "drone"]) if m in modes_ok and m != "pipe"]
    for m in base.get("modes", []):
        if m not in modes_ok:
            warnings.append(f"mode {m} is not unlocked {at_basis}; not used")
    # hub: optional. "none" (or topology "direct") plans without central storage: direct arcs, targets at the factory docks
    hub_pos = base.get("hub", "auto")
    topology = base.get("topology", "hub")
    no_hub = hub_pos == "none" or topology == "direct"
    if no_hub:
        if topology not in ("direct", "hub"):
            warnings.append(f"topology {topology} needs a hub; with \"hub\": \"none\" the plan is direct")
        topology = "direct"
        if hub_pos not in ("none", "auto"):
            warnings.append("topology direct: the hub position is not used")
        hub_pos = "none"
    power_cfg = base.get("power", {})
    grid = power_cfg.get("source", "plant") == "grid"
    if grid:
        tie = power_cfg.get("tieIn")
        if not (isinstance(tie, list) and len(tie) >= 2):
            print(json.dumps({"error": "power.source 'grid' needs power.tieIn [x, y, z]: where the existing grid's line ends"})); sys.exit(1)
        tie = [float(tie[0]), float(tie[1]), float(tie[2]) if len(tie) > 2 else 0.0]
        spare = float(power_cfg.get("spareMW", 0.0))
    # nodes the save already mines (the viewer run's world.json): excluded with existing.usedNodes 'exclude'
    used_ids, ex_info = set(), {"usedNodes": (base.get("existing") or {}).get("usedNodes", "ignore")}
    if ex_info["usedNodes"] == "exclude":
        ex_dir = opt(argv, "--existing", None)
        wj = os.path.join(ex_dir, "world.json") if ex_dir else None
        if wj and os.path.exists(wj):
            used_ids = {n["id"] for n in json.load(open(wj)).get("nodes", []) if n.get("used")}
            ex_info.update({"read": True, "usedInSave": len(used_ids)})
        else:
            ex_info["read"] = False
            warnings.append("existing.usedNodes 'exclude': no viewer run with world.json (base.py --viewer or --terrain), so nodes the save already mines are not excluded")

    # --- factories: one per target unless given; per-unit needs from solve.py ---
    targets = base["targets"]
    factories = base["factories"] if "factories" in base else [{"id": "F-" + "".join(w[0] for w in t["item"].split()).upper(), "item": t["item"]} for t in targets]
    # sources: plants planned or built elsewhere (another base run, the save), each a supply point with its output rates
    src_cfg = base.get("sources") or []
    # yards (docs/13 principle 5): a site's station with storage, built before its plant. It receives the site's building
    # materials from the hub over a build window ("build" {item: qty}, "windowMin") and its running inputs ("inputs"
    # {item: rate}); "ships" {item: rate} goes back to the hub on the same trains (a yard that ships is also a source).
    # "via" pins the vehicle modes of its links (["train"]; ["truck"] for the last mile off the trunk).
    yard_cfg = base.get("yards") or []
    yards = []
    for y in yard_cfg:
        win = float(y.get("windowMin", 120.0))
        need = defaultdict(float)
        for i, q in (y.get("build") or {}).items():
            need[by_name.get(i.lower(), i)] += float(q) / win
        for i, r_ in (y.get("inputs") or {}).items():
            need[by_name.get(i.lower(), i)] += float(r_)
        bad_i = [i for i in need if i not in items]
        if bad_i:
            print(json.dumps({"error": f"yard {y['id']}: unknown items {bad_i}"})); sys.exit(1)
        at = [float(v) for v in y["at"]] + ([0.0] if len(y["at"]) < 3 else [])
        yards.append({**y, "pos": at[:3], "need": dict(need), "windowMin": win})
        if y.get("ships"):
            src_cfg = src_cfg + [{"id": y["id"], "at": y["at"], "items": y["ships"], "note": y.get("note"), "plan": y.get("plan"), "yard": True}]
    yard_ids = {y["id"] for y in yards}
    rail_cfg = base.get("rail") or {}
    trunk = rail_cfg.get("network") == "trunk"   # every train link runs on one shared network (double track, block signals)
    maxt = [t for t in targets if t["rate"] == "max"]
    if len(maxt) > 1:
        print(json.dumps({"error": "only one target can be 'max'"})); sys.exit(1)

    def run_solve(f, rate, path):
        cmd = [sys.executable, "-I", os.path.join(HERE, "solve.py"), gdfile, f["item"], str(rate), path, "--tier", str(tier),
               "--mam", mam, "--alternates", base.get("alternates", "none")] + (["--unlocks", ufile] if ufile else [])
        if f.get("buy"):
            cmd += ["--buy", ",".join(f["buy"])]
        ext = [k for k, v in (f.get("inputs") or {}).items() if isinstance(v, dict) and v.get("supply") == "external"]
        if ext:   # filled at the plant's input dock from outside the base: not a hub need
            cmd += ["--external", ",".join(ext)]
        if f.get("outputs"):   # extra delivered products, at the factory's rate (one balance row and arc or dock each)
            k = rate / f["nominal"]
            # Rounding a repeating ratio here can introduce a spurious refinery
            # at a near-zero clock to cover a few microlitres of residual fuel.
            cmd += ["--also", ",".join(f"{i}={v * k!r}" for i, v in f["outputs"].items())]
        if f.get("byproducts"):
            cmd += ["--byproducts", ",".join(f"{i}={v}" for i, v in f["byproducts"].items())]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode != 0 or not os.path.exists(path):
            print(json.dumps({"error": f"solve.py failed for {f['id']}: {(r.stdout + r.stderr)[-400:]}"})); sys.exit(1)
        return json.load(open(path))

    for f in factories:
        t = next((t for t in targets if t["item"].lower() == f["item"].lower()), None)
        nominal = float(t["rate"]) if t and t["rate"] != "max" else 1.0
        f["nominal"] = nominal
        p = run_solve(f, nominal, os.path.join(outdir, "plans", f"{f['id']}-unit.json"))
        cls_of = lambda r: r.get("itemClass") or by_name[r["item"].lower()]
        # needs: the plan's net raw draw plus what it buys (raw[] kind 'buy'); water is drawn at the site (f["waterPU"]);
        # external inputs come in at the input dock (no arc, no hub need)
        fl = [r for r in p["raw"] if r.get("fluid") and cls_of(r) != WATER]
        wells = [r for r in fl if r.get("kind") != "buy" and cls_of(r) != "Desc_LiquidOil_C"]
        if wells:   # crude oil comes from oil nodes, fluids from other plants by pipe; resource wells are not planned
            print(json.dumps({"error": f"{f['id']} needs " + ", ".join(f"{r['item']} {r['perMin']:g} m3/min" for r in wells)
                              + " from resource wells (Resource Well Pressurizer): not planned yet"})); sys.exit(1)
        f["product"] = by_name[f["item"].lower()]
        f["needs"] = {cls_of(r): r["perMin"] / nominal for r in p["raw"] if cls_of(r) != WATER}
        f["waterPU"] = sum(r["perMin"] for r in p["raw"] if cls_of(r) == WATER) / nominal
        # products: the main product first, then the extra outputs, then the by-products exported through the dock
        f["products"] = {f["product"]: 1.0}
        for x in p.get("products", []):
            c = cls_of(x)
            if c != f["product"]:
                f["products"][c] = f["products"].get(c, 0.0) + x["perMin"] / nominal
        f["outlets"] = []   # by-products that leave the plant through the dock, a sink or a store (per unit)
        for e in p.get("exports", []):
            c = cls_of(e)
            f["outlets"].append({"item": c, "perUnit": e["perMin"] / nominal, "to": e["to"]})
            if e["to"] == "dock":
                f["products"][c] = f["products"].get(c, 0.0) + e["perMin"] / nominal
        f["external"] = {cls_of(x): x["perMin"] / nominal for x in p.get("external", [])}
        f["powerPerUnit"] = p["totals"]["powerMW"] / nominal
        f["peakPerUnit"] = p["totals"].get("powerMaxMW", p["totals"]["powerMW"]) / nominal
        if f["waterPU"] > 0:
            wsrc = (f.get("water") or {}).get("source", "auto")
            if wsrc == "well":
                print(json.dumps({"error": f"{f['id']}: water from a resource well (water.source 'well') comes with WP6; use 'extractor'"})); sys.exit(1)
            if wsrc not in ("extractor", "auto"):
                print(json.dumps({"error": f"{f['id']}: water.source must be 'extractor', 'well' or 'auto', not {wsrc!r}"})); sys.exit(1)
    prod_by = {}
    for f in factories:
        for i in f["products"]:
            prod_by.setdefault(i, []).append(f)
    for f in factories:
        for i in f["needs"]:
            if i not in raws and i not in prod_by:
                issues.append(f"{f['id']} buys {name(i)} from the hub but no factory makes it" if not no_hub else
                              f"{f['id']} buys {name(i)} but no factory of the plan makes it (or declare it in inputs with supply 'external')")
        decl = f.get("inputs") or {}
        for i in f["external"]:
            d = decl.get(name(i)) or {}
            if d.get("rate") is None:
                warnings.append(f"{f['id']}: external input {name(i)} has no rate: the plan may draw any amount at the input dock")
    src_items = {by_name.get(i.lower(), i) for s_ in src_cfg for i in (s_.get("items") or {})}
    for t in targets:
        if by_name.get(t["item"].lower()) not in prod_by and by_name.get(t["item"].lower()) not in src_items:
            issues.append(f"target {t['item']}: no factory or source of the plan makes it (add it to a factory's item or outputs, or to a source)")

    # --- candidate nodes and outposts ---
    need_raw = {i for f in factories for i in f["needs"] if i in raws}
    gen = power_cfg.get("generator", "auto")
    if grid:   # power from the existing grid: no power plant, no generator coal
        gen = None
    if gen == "auto":
        gen = "Build_GeneratorCoal_C" if "Build_GeneratorCoal_C" in tl["buildings"] else None
    if gen == "none":
        gen = None
    if gen and gen not in tl["buildings"]:
        warnings.append(f"{gen} not unlocked {at_basis}"); gen = None
    gen_fuel = None   # {"item", "perMin" per generator, "water" per generator}
    if gen:
        fuels = gd["buildings"][gen].get("fuels") or []
        want = str(power_cfg.get("fuel") or "").lower()
        fe = next((x for x in fuels if want and name(x["fuel"]["itemClassName"]).lower() == want), fuels[0] if fuels else None)
        if not fe:
            warnings.append(f"{gen} has no fuel in the game data"); gen = None
        else:
            gen_fuel = {"item": fe["fuel"]["itemClassName"], "perMin": float(fe["fuel"]["perMinute"]), "water": float((fe.get("supplemental") or {}).get("perMinute") or 0.0)}
            fi = gen_fuel["item"]
            if fi in raws and not is_fluid(fi):
                need_raw.add(fi)
            elif fi not in prod_by:
                issues.append(f"PP-1 burns {name(fi)}: no factory of the plan makes it (add a factory with item {name(fi)!r})")
    export_mw = float(power_cfg.get("exportMW", 0.0))   # power the plant gives the existing grid, beyond this plan's own demand
    reg = base.get("region", {})
    centre = reg.get("center") or (hub_pos[:2] if isinstance(hub_pos, list) else None)
    radius = float(reg.get("radiusM", 1500))
    excl = set(base.get("excludeNodes", []))
    # pins ("nodes" {item: [ids]}) and the factory's own nodes ("localNodes")
    pins = {}
    for f in factories:
        f["pins"] = {}
        for nm, ids in (f.get("nodes") or {}).items():
            c = by_name.get(nm.lower(), nm)
            f["pins"][c] = set(ids)
            pins.setdefault(c, set()).update(ids)
    local_of = {nid: f for f in factories for nid in (f.get("localNodes") or [])}

    def open_item(c):
        """Some consumer of item c takes it from any node (not only pinned ones): unpinned factories, the power plant's coal."""
        return any(c in f["needs"] and c not in f["pins"] for f in factories) or bool(gen_fuel and c == gen_fuel["item"])
    nodes, local_nodes, gd_nodes = [], [], {n["id"]: n for n in D["resourceNodes"]}
    for f in factories:
        f["local"] = []
        for nid in f.get("localNodes") or []:
            n = gd_nodes.get(nid)
            if not n or n["kind"] != "resourceNode":
                issues.append(f"{f['id']}: local node {nid} is not a resource node in the game data (wells and oil come with WP6)"); continue
            if n["resourceClass"] not in f["needs"]:
                warnings.append(f"{f['id']}: local node {nid} ({name(n['resourceClass'])}) is not needed by the plan; not mined"); continue
            if nid in excl:
                warnings.append(f"{f['id']}: local node {nid} is in excludeNodes; not mined"); continue
            if nid in used_ids:
                warnings.append(f"{f['id']}: local node {nid} is already mined in the save")
            if not ext_tiers(n["resourceClass"]):
                warnings.append(f"{f['id']}: no extractor for {name(n['resourceClass'])} is unlocked {at_basis}; local node {nid} not used"); continue
            pos = [n["x"] / 100, n["y"] / 100, n["z"] / 100]
            nd = {"id": nid, "item": n["resourceClass"], "purity": n["purity"], "pos": pos, "cap": node_cap(n["resourceClass"], n["purity"]),
                  "local": f["id"], "pinned": True}
            f["local"].append(nd); local_nodes.append(nd)
    for c, ids in pins.items():
        for nid in ids:
            if nid not in gd_nodes:
                issues.append(f"pinned node {nid} ({name(c)}) is not in the game data")
            elif gd_nodes[nid]["resourceClass"] != c:
                issues.append(f"pinned node {nid} holds {name(gd_nodes[nid]['resourceClass'])}, not {name(c)}")
            elif nid in excl:
                warnings.append(f"pinned node {nid} is in excludeNodes; not used")
            elif nid in used_ids:
                warnings.append(f"pinned node {nid} ({name(c)}) is already mined in the save")
    for n in D["resourceNodes"]:
        if n["kind"] != "resourceNode" or n["resourceClass"] not in need_raw or n["id"] in excl or not ext_tiers(n["resourceClass"]) or n["id"] in local_of:
            continue
        c = n["resourceClass"]
        pinned = n["id"] in pins.get(c, ())
        if c in pins and not pinned and not open_item(c):
            continue   # every consumer of this item names its nodes
        if n["id"] in used_ids and not pinned:
            continue   # the save already mines it
        pos = [n["x"] / 100, n["y"] / 100, n["z"] / 100]
        if centre and dist(pos, centre) > radius and not pinned:
            continue
        cap = node_cap(c, n["purity"])
        nodes.append({"id": n["id"], "item": c, "purity": n["purity"], "pos": pos, "cap": cap, "pinned": pinned})
    if not nodes and not local_nodes and need_raw:
        print(json.dumps({"error": "no usable nodes in the region"})); sys.exit(1)
    outposts = []
    for n in sorted(nodes, key=lambda n: (n["pos"][0], n["pos"][1])):   # a pinned node is its own outpost
        o = None if n["pinned"] else next((o for o in outposts if not o["pinned"] and dist(o["seed"], n["pos"]) <= CLUSTER_M), None)
        if not o:
            o = {"seed": n["pos"], "nodes": [], "pinned": n["pinned"]}; outposts.append(o)
        o["nodes"].append(n)
    for k, o in enumerate(outposts):
        xs = np.array([n["pos"] for n in o["nodes"]])
        o["pos"] = [round(float(v), 1) for v in xs.mean(axis=0)]
        # A dock can stand on piers above the node. Keep the miner on its real terrain.
        heights = {float(base["outpostFloors"][n["id"]]) for n in o["nodes"] if n["id"] in base.get("outpostFloors", {})}
        if heights:
            if len(heights) != 1 or not math.isfinite(next(iter(heights))):
                raise ValueError(f"Expected one finite dock elevation for {o['nodes'][0]['id']}")
            o["pos"][2] = heights.pop()
            o["raisedDock"] = True
        o["items"] = sorted({n["item"] for n in o["nodes"]})
        o["id"] = f"OP-{k + 1:02d}-" + "".join(name(i).split()[0][:2] for i in o["items"])
        for n in o["nodes"]:
            n["outpost"] = o["id"]
            n["collectM"] = dist(n["pos"], o["pos"]) * BELT_DETOUR + 10.0 + abs(n["pos"][2] - o["pos"][2])   # the climb counts
    for sc in src_cfg:   # a source is an outpost that ships made items from its output dock (no miners)
        at = [float(v) for v in sc["at"]] + ([0.0] if len(sc["at"]) < 3 else [])
        sn = [{"id": f"{sc['id']}:{name(by_name[i.lower()])}", "item": by_name[i.lower()], "purity": "normal", "pos": at[:3], "cap": float(r_),
               "pinned": True, "source": sc["id"], "outpost": sc["id"], "collectM": 0.0} for i, r_ in (sc.get("items") or {}).items()]
        outposts.append({"id": sc["id"], "seed": at[:3], "pos": at[:3], "nodes": sn, "pinned": True, "source": True, "yard": bool(sc.get("yard")),
                         "items": sorted({n["item"] for n in sn}), "note": sc.get("note"), "plan": sc.get("plan")})

    # --- site positions ---
    def auto_hub():
        demand = {i: 0.0 for i in need_raw}
        for n in nodes:
            demand[n["item"]] += 0  # equal weight: centroid of the outposts that matter
        if not outposts:   # every raw item comes from the factories' own nodes (or nothing is mined: the region centre)
            pts = [n["pos"] for n in local_nodes] or [f["at"] for f in factories if f.get("at")] or ([list(centre[:2]) + [0.0]] if centre else [[0.0, 0.0, 0.0]])
            pts = [list(p[:2]) + [p[2] if len(p) > 2 else 0.0] for p in pts]
            return [round(float(v), 1) for v in np.array(pts, dtype=float).mean(axis=0)]
        w = np.array([sum(n["cap"] for n in o["nodes"]) for o in outposts])
        p = np.array([o["pos"] for o in outposts])
        return [round(float(v), 1) for v in (w[:, None] * p).sum(axis=0) / w.sum()]
    # the hub, or (no hub) the point the factories without a position are placed around
    hub = hub_pos if isinstance(hub_pos, list) else auto_hub()
    sites = {} if no_hub else {"HUB": {"id": "HUB", "kind": "storage", "pos": hub}}
    for k, f in enumerate(factories):
        ang = 2 * math.pi * (k + 0.5) / max(1, len(factories) + (1 if gen else 0))
        f["pos"] = f.get("at") or [round(hub[0] + 220 * math.cos(ang), 1), round(hub[1] + 220 * math.sin(ang), 1), hub[2]]
        sites[f["id"]] = {"id": f["id"], "kind": "production", "pos": f["pos"]}
        for n in f["local"]:   # the belt from the factory's own node to its intake (the climb counts)
            n["collectM"] = dist(n["pos"], f["pos"]) * BELT_DETOUR + 10.0 + abs(n["pos"][2] - f["pos"][2])
    if gen:
        pp = power_cfg.get("site", "auto")
        pp = pp if isinstance(pp, list) else [round(hub[0] - 260, 1), round(hub[1], 1), hub[2]]
        sites["PP-1"] = {"id": "PP-1", "kind": "power", "pos": pp}
        if not power_cfg.get("waterConfirmed") and gen_fuel and gen_fuel["water"] > 0:
            warnings.append("PP-1: water extractors assume open water at the power plant site; confirm in the game or set power.site")
    for o in outposts:
        sites[o["id"]] = {"id": o["id"], "kind": "outpost", "pos": o["pos"]}
    for y in yards:
        sites[y["id"]] = {"id": y["id"], "kind": "yard", "pos": y["pos"]}
    for f in factories:   # water at the site: extractors at water.at (or at the site), a main to the plant, a pump by head
        if f["waterPU"] <= 0:
            continue
        w = f.get("water") or {}
        at = w.get("at")
        if at:
            at = [float(at[0]), float(at[1]), float(at[2]) if len(at) > 2 else f["pos"][2]]
            f["wMainM"] = dist(at, f["pos"]) * BELT_DETOUR + abs(f["pos"][2] - at[2])
            f["wRise"] = f["pos"][2] - at[2]
        else:
            f["wMainM"], f["wRise"] = 30.0, 0.0
            warnings.append(f"{f['id']}: water extractors assume open water at the site; set water.at (and check it in the game)")
        f["wAt"] = at
        if at and not w.get("confirmed"):
            warnings.append(f"{f['id']}: the water at ({at[0]:.0f}, {at[1]:.0f}, z {at[2]:.0f}) is not confirmed in the game (water.confirmed false)")

    # --- arcs ---
    arcs = []

    def arc(a, b, its):
        arcs.append({"from": a, "to": b, "items": sorted(its), "d": dist(sites[a]["pos"], sites[b]["pos"]), "dz": sites[b]["pos"][2] - sites[a]["pos"][2]})
    def serves(o, f, i):
        """Outpost o may feed item i to factory f: f needs it, and when f pins its nodes for i, o holds one of them."""
        return i in f["needs"] and (i not in f["pins"] or any(n["id"] in f["pins"][i] for n in o["nodes"] if n["item"] == i))
    if not no_hub:   # solids through the hub; fluids never pass it (they go straight, by pipe)
        for o in outposts:
            its = [i for i in o["items"] if not is_fluid(i)]
            if its:
                arc(o["id"], "HUB", its)
        for f in factories:
            ins = [i for i in f["needs"] if not is_fluid(i)]
            if ins:
                arc("HUB", f["id"], ins)
            outs = [i for i in f["products"] if not is_fluid(i)]
            if outs:
                arc(f["id"], "HUB", outs)
        if gen_fuel and not is_fluid(gen_fuel["item"]):
            arc("HUB", "PP-1", [gen_fuel["item"]])
        for y in yards:   # the yard's building materials and running inputs come from the hub
            ins = [i for i in y["need"] if not is_fluid(i)]
            if ins:
                arc("HUB", y["id"], ins)
    elif yards:
        issues.append("yards need a hub: their materials come from the hub's storage")
    for a in arcs:   # a yard's links run on the modes it names (its station on the trunk, or a truck depot: the last mile)
        y = next((y for y in yards if y["id"] in (a["from"], a["to"]) and y.get("via")), None)
        if y:
            a["modes"] = [m for m in y["via"] if m in modes_ok]
    for o in outposts:
        for f in factories:
            its = [i for i in o["items"] if serves(o, f, i) and (topology in ("mixed", "direct") or is_fluid(i))]
            if its:
                arc(o["id"], f["id"], its)
        if gen_fuel and gen_fuel["item"] in o["items"] and (topology in ("mixed", "direct") or is_fluid(gen_fuel["item"])):
            arc(o["id"], "PP-1", [gen_fuel["item"]])
    # a factory that buys an item takes it straight from the factories that make it (no hub: every item; else fluids)
    for f in factories:
        for g_ in factories:
            its = [i for i in f["needs"] if g_ is not f and i in g_["products"] and (no_hub or is_fluid(i))]
            if its:
                arc(g_["id"], f["id"], its)
    if gen_fuel and gen_fuel["item"] not in raws:   # the power plant's fuel from the factories that make it
        for f in factories:
            if gen_fuel["item"] in f["products"] and (no_hub or is_fluid(gen_fuel["item"])):
                arc(f["id"], "PP-1", [gen_fuel["item"]])

    # --- model, solved until factory power per unit is stable (plans are re-solved at the final rates) ---
    plan_cache = {}
    mw_of = lambda m: gd["buildings"][m["class"]].get("powerConsumption") or 5
    EPS = 1e-3   # tier bands are half-open: a flow on a band's lower edge belongs to the tier below

    def tier_bands(M, tag, flow_var, table, g, top_ub, cost_of, power=None):
        """Binaries z_t (one tier at most) with lb_t z_t <= flow <= ub_t z_t: tier t carries flow x growth above the previous
        tier's rate up to its own (the top tier up to top_ub). Returns ({tier: z}, lower row, upper row); the caller adds
        the rows and caps sum(z) at one."""
        zs, lo, hi = {}, {flow_var: 1.0}, {flow_var: 1.0}
        for k, t in enumerate(table):
            z = M.var(f"z:{tag}:{t['tier']}", 0, 1, cost_of(t), integer=True)
            ub = top_ub if k == len(table) - 1 else min(t["rate"] / g, top_ub)
            lb = 0.0 if k == 0 else table[k - 1]["rate"] / g + EPS
            hi[z] = -ub; lo[z] = -lb; zs[t["tier"]] = z
            if power is not None:
                power[z] = power.get(z, 0.0) + mw_of(t) * clock ** 1.321928
        return zs, lo, hi
    for iteration in range(5):
        # --- model ---
        M = Model()
        bsum = lambda co, j, v: co.__setitem__(j, co.get(j, 0.0) + v)
        power_terms = {}   # var -> MW per unit
        for n in nodes + local_nodes:   # one miner per node, its tier by need: rate x purity >= min(e x growth, top miner x purity)
            p_ = PURITY[n["purity"]]
            g_ = growth(n["item"])
            mt = [dict(t, rate=t["rate"] * p_) for t in ext_tiers(n["item"])]   # what each miner tier gives on this node
            n["b"] = M.var(f"b:{n['id']}", 0, 1, 0.0, integer=True)
            n["e"] = M.var(f"e:{n['id']}", 0, n["cap"], 0.0)
            ctab, crate = carrier(n["item"])   # collector: a belt, or a pipe from an oil extractor
            cost = lambda t: (t["cost"] + n["collectM"] * tier_for(ctab, min(t["rate"], crate))["perM"] + bcost("Build_PowerPoleMk1_C"))
            n["z"], lo, hi = tier_bands(M, f"miner:{n['id']}", n["e"], mt, g_, n["cap"], cost, power_terms)
            M.add(hi, hi=0.0); M.add(lo, lo=0.0)
            M.add({n["b"]: 1.0, **{z: -1.0 for z in n["z"].values()}}, 0.0, 0.0)
        for o in outposts:
            for n in o["nodes"] if o.get("source") else []:
                n["b"] = M.var(f"b:{n['id']}", 1.0, 1.0, 0.0)
                # a yard's output always leaves on the trains (to the hub), so its station is sized for the return load
                n["e"] = M.var(f"e:{n['id']}", n["cap"] if o.get("yard") else 0, n["cap"], 0.0)
        for f in factories:
            f["rho"] = M.var(f"rho:{f['id']}", 0, np.inf)
        T = M.var("T", 0, np.inf) if maxt else None
        st_truck, st_train, st_drone = bcost("Build_TruckStation_C"), bcost("Build_TrainStation_C") + bcost("Build_TrainDockingStation_C"), bcost("Build_DroneStation_C")
        rail_per_m = bcost("Build_RailroadTrack_C") / 12.0
        car_cost = 5 * rawcost("Desc_ModularFrame_C") + 10 * rawcost("Desc_SteelPipe_C") + 10 * rawcost("Desc_SteelPlate_C")
        for f in factories:   # the plan's machines, and its water extractors (linear in the flow: an upper bound at part clock)
            power_terms[f["rho"]] = f["powerPerUnit"] + WATER_MW * f["waterPU"] / WATER_RATE
        truck_vars = []
        # shortest link each vehicle mode may serve. Vehicle build costs are not in the game data, so without this a
        # truck route (two stations, 40 MW, 15 coal/min) undercuts a 300 m belt; players use vehicles for long hauls
        min_m = {"truck": 600.0, "train": 600.0, "drone": 300.0, **{k: float(v) for k, v in (base.get("minLinkM") or {}).items()}}
        max_belt = float(base.get("maxBeltM", np.inf))   # principle 5: belts inside a district, rail (or vehicles) between districts
        truck_max = float(base.get("truckMaxM", np.inf))  # principle 5: trucks only for the last mile
        for a in arcs:
            a["f"] = {i: M.var(f"f:{a['from']}>{a['to']}:{i}") for i in a["items"]}
            a["y"] = {}
            L = a["d"]
            am = a.get("modes") or modes   # a yard may pin its modes ("via")
            solid_c = [i for i in a["items"] if not is_fluid(i)]
            use_coll = sort_ok and "belt" in am and L <= max_belt and len(solid_c) > 1 and "HUB" in (a["from"], a["to"])
            if "belt" in am and L <= max_belt and not use_coll:   # (with a collector belt, no single-item belts: one standard)   # one belt per item, its tier by need; extra top-tier belts only above the top tier
                a["nb"] = {}
                Lb = L * BELT_DETOUR + abs(a["dz"])   # the climb counts
                for i in a["items"]:
                    if is_fluid(i):
                        continue
                    tag = f"{a['from']}>{a['to']}:{i}"
                    y = M.var(f"y:belt:{tag}")
                    zs, lo, hi = tier_bands(M, f"belt:{tag}", y, belt_tiers, growth(i), belt_rate, lambda t: Lb * t["perM"])
                    mx = M.var(f"m:belt:{tag}", 0, 50, Lb * belt_tiers[-1]["perM"], integer=True)
                    hi[mx] = -belt_rate
                    M.add(hi, hi=0.0); M.add(lo, lo=0.0)
                    M.add({z: 1.0 for z in zs.values()}, hi=1.0)   # one tier per belt
                    M.add({mx: 1.0, zs[belt_tiers[-1]["tier"]]: -50.0}, hi=0.0)
                    a["y"][("belt", i)] = y; a["nb"][i] = zs[belt_tiers[0]["tier"]]
            # a collector belt (standard, with Smart Splitters): one mixed belt into or out of the hub, where the terminal's
            # sort line drops each item on its bay (docs/13 principle 3): instead of one belt per item
            if use_coll:
                Lb = L * BELT_DETOUR + abs(a["dz"])
                tag = f"{a['from']}>{a['to']}:collector"
                tsum = M.var(f"t:{tag}")
                ysc = {i: M.var(f"y:collector:{a['from']}>{a['to']}:{i}") for i in solid_c}
                M.add({tsum: 1.0, **{y: -1.0 for y in ysc.values()}}, 0.0, 0.0)
                gc = max(growth(i) for i in solid_c)
                zs, lo, hi = tier_bands(M, f"belt:{tag}", tsum, belt_tiers, gc, belt_rate, lambda t: Lb * t["perM"])
                mx = M.var(f"m:belt:{tag}", 0, 50, Lb * belt_tiers[-1]["perM"], integer=True)
                hi[mx] = -belt_rate
                M.add(hi, hi=0.0); M.add(lo, lo=0.0)
                M.add({z: 1.0 for z in zs.values()}, hi=1.0)
                M.add({mx: 1.0, zs[belt_tiers[-1]["tier"]]: -50.0}, hi=0.0)
                for i, y in ysc.items():
                    a["y"][("collector", i)] = y
                a["collector"] = tuple(solid_c)
            trips = {}
            if "truck" in am and min_m["truck"] < L <= truck_max:
                trips["truck"] = (2 * L * TRUCK["detour"] / TRUCK["speed"] + 2 * TRUCK["dockS"]) / 60.0
            if "train" in am and L > min_m["train"]:
                trips["train"] = (2 * L * TRAIN["detour"] / TRAIN["speed"] + 2 * TRAIN["dockS"]) / 60.0 + TRAIN["accelMin"]
            if "drone" in am and L > min_m["drone"]:
                trips["drone"] = (2 * L / DRONE["speed"] + 2 * DRONE["dockS"]) / 60.0
            a["trip"] = trips
            a["veh"] = {}
            # one vehicle route per item unless Smart Splitters are unlocked (a mixed load must be sorted at the receiving end)
            solid = [i for i in a["items"] if not is_fluid(i)]
            groups = ([tuple(solid)] if sort_ok else [(i,) for i in solid]) if solid else []
            fl_its = [i for i in a["items"] if is_fluid(i)]
            if fl_its:   # pipes: one per fluid, tier by need, extra top-tier pipes above it; pumps on the climb
                Lp = L * BELT_DETOUR + abs(a["dz"])
                chain = FL.pump_chain(tl["pumps"], max(0.0, a["dz"]), head0=SOURCE_HEAD)
                pc = sum(bcost(t["class"]) for t, _ in chain) if chain else 0.0
                if not pipe_tiers or chain is None:
                    warnings.append(f"{a['from']} -> {a['to']}: no pipe or pump unlocked {at_basis} for a {a['dz']:.0f} m climb; fluids cannot use this link")
                for i in fl_its:
                    tag = f"{a['from']}>{a['to']}:{i}"
                    y = M.var(f"y:pipe:{tag}")
                    a["y"][("pipe", i)] = y
                    if not pipe_tiers or chain is None:
                        M.ub[y] = 0.0
                        continue
                    zs, lo, hi = tier_bands(M, f"pipe:{tag}", y, pipe_tiers, growth(i), pipe_rate, lambda t: Lp * t["perM"] + pc)
                    mx = M.var(f"m:pipe:{tag}", 0, 50, Lp * pipe_tiers[-1]["perM"] + pc, integer=True)
                    hi[mx] = -pipe_rate
                    M.add(hi, hi=0.0); M.add(lo, lo=0.0)
                    M.add({z: 1.0 for z in zs.values()}, hi=1.0)
                    M.add({mx: 1.0, zs[pipe_tiers[-1]["tier"]]: -50.0}, hi=0.0)
            for m, rt in trips.items():
                for grp in groups:
                    ys = {i: M.var(f"y:{m}:{a['from']}>{a['to']}:{i}") for i in grp}
                    for i, y in ys.items():
                        a["y"][(m, i)] = y
                    tag = f"{a['from']}>{a['to']}:{'+'.join(grp)}"
                    if m == "truck":
                        s = M.var(f"s:truck:{tag}", 0, 1, 2 * st_truck, integer=True)
                        v = M.var(f"v:truck:{tag}", 0, 20, 1.0, integer=True)
                        M.add({**{y: 1.0 / stack(i) for i, y in ys.items()}, v: -TRUCK["util"] * TRUCK["slots"] / rt}, hi=0.0)
                        M.add({v: 1.0, s: -20.0}, hi=0.0)
                        M.add({**{y: 1.0 for y in ys.values()}, s: -2 * belt_rate}, hi=0.0)
                        a["veh"][(m, grp)] = {"s": s, "n": v}; power_terms[s] = 2 * 20.0; truck_vars.append(v)
                    elif m == "train":
                        s = M.var(f"s:train:{tag}", 0, 1, 2 * bcost("Build_TrainStation_C") + L * TRAIN["detour"] * rail_per_m * (0.2 if trunk else 1.0), integer=True)
                        c = M.var(f"c:train:{tag}", 0, TRAIN["maxCars"], 2 * bcost("Build_TrainDockingStation_C") + car_cost, integer=True)
                        M.add({**{y: 1.0 / stack(i) for i, y in ys.items()}, c: -TRAIN["util"] * TRAIN["slots"] / rt}, hi=0.0)
                        M.add({c: 1.0, s: -TRAIN["maxCars"]}, hi=0.0)
                        M.add({c: -1.0, s: 1.0}, hi=0.0)
                        M.add({**{y: 1.0 for y in ys.values()}, c: -2 * belt_rate}, hi=0.0)
                        a["veh"][(m, grp)] = {"s": s, "n": c}; power_terms[s] = (0.0 if trunk else 2 * 50.0) + TRAIN["locoMW"]; power_terms[c] = 2 * 50.0 * TRAIN["platformDuty"]
                    elif m == "drone":
                        d = M.var(f"d:drone:{tag}", 0, DRONE["max"], 2 * st_drone, integer=True)
                        M.add({**{y: 1.0 / stack(i) for i, y in ys.items()}, d: -DRONE["util"] * DRONE["slots"] / rt}, hi=0.0)
                        M.add({**{y: 1.0 for y in ys.values()}, d: -2 * belt_rate}, hi=0.0)
                        a["veh"][(m, grp)] = {"n": d}; power_terms[d] = 2 * 100.0
            for i in a["items"]:   # flow = sum over modes
                co = {a["f"][i]: 1.0}
                for (m, ii), y in a["y"].items():
                    if ii == i:
                        co[y] = -1.0
                M.add(co, 0.0, 0.0)
            for v in a["f"].values():   # tiny cost per unit of flow: prefer short paths, no idle circulation
                M.c[v] += 1e-4 * L
        # balances
        for o in outposts:
            for i in o["items"]:
                co = {n["e"]: 1.0 for n in o["nodes"] if n["item"] == i}
                for a in arcs:
                    if a["from"] == o["id"] and i in a["f"]:
                        co[a["f"][i]] = -1.0
                M.add(co, 0.0, 0.0)
        hub_items = sorted({i for a in arcs for i in a["items"] if a["to"] == "HUB" or a["from"] == "HUB"})
        for i in hub_items:
            co = {}
            for a in arcs:
                if a["to"] == "HUB" and i in a["f"]:
                    bsum(co, a["f"][i], 1.0)
                if a["from"] == "HUB" and i in a["f"]:
                    bsum(co, a["f"][i], -1.0)
            t = next((t for t in targets if by_name[t["item"].lower()] == i), None)
            if i == "Desc_Coal_C":   # truck fuel is drawn at the hub
                for v in truck_vars:
                    co[v] = co.get(v, 0.0) - truck_fuel
            if t and t["rate"] == "max":
                co[T] = -1.0; M.add(co, 0.0, np.inf)
            else:
                M.add(co, float(t["rate"]) if t else 0.0, np.inf)
        for f in factories:
            for i, per in f["needs"].items():   # arcs in, plus the factory's own nodes
                co = {f["rho"]: -per}
                for a in arcs:
                    if a["to"] == f["id"] and i in a["f"]:
                        co[a["f"][i]] = 1.0
                for n in f["local"]:
                    if n["item"] == i:
                        co[n["e"]] = 1.0
                M.add(co, 0.0, 0.0)
            f["dock"] = {}
            for i, per in f["products"].items():   # every product leaves on its arcs (or, without a hub, at the output dock)
                co = {f["rho"]: -per}
                for a in arcs:
                    if a["from"] == f["id"] and i in a["f"]:
                        co[a["f"][i]] = 1.0
                if no_hub or is_fluid(i):   # with a hub, fluids not piped to another site stay at the plant's dock
                    f["dock"][i] = M.var(f"d:{f['id']}:{i}")
                    co[f["dock"][i]] = 1.0
                M.add(co, 0.0, 0.0)
            decl = f.get("inputs") or {}
            for i, per in f["external"].items():   # external inputs: bounded by the declared rate at the input dock
                r_ = (decl.get(name(i)) or {}).get("rate")
                if r_ is not None and per > 0:
                    M.add({f["rho"]: per}, hi=float(r_) + 1e-6)
            if f["waterPU"] > 0:   # water extractors at the site, 120 m3/min each
                wcost = bcost("Build_WaterPump_C")
                f["wx"] = M.var(f"w:{f['id']}", 0, 500, wcost, integer=True)
                M.add({f["wx"]: WATER_RATE, f["rho"]: -f["waterPU"]}, 0.0, np.inf)
        for y in yards:   # a yard receives exactly its building materials (over the window) and its running inputs
            for i, r_ in y["need"].items():
                co = {a["f"][i]: 1.0 for a in arcs if a["to"] == y["id"] and i in a["f"]}
                if co:
                    M.add(co, r_, r_ + 1e-6)
        if no_hub:   # targets: delivered at the output docks of the factories that make them
            for t in targets:
                i = by_name.get(t["item"].lower())
                co = {f["dock"][i]: 1.0 for f in factories if i in f["dock"]}
                if t["rate"] == "max":
                    co[T] = -1.0; M.add(co, 0.0, np.inf)
                else:
                    M.add(co, float(t["rate"]), np.inf)
        if "Desc_Coal_C" not in hub_items:
            for v in truck_vars:
                M.ub[v] = 0.0
            if truck_vars:
                warnings.append("no coal reaches the hub, so trucks (which burn fuel) are not used" if not no_hub else
                                "no hub: trucks (which burn coal at the hub) are not used")
        margin = float(power_cfg.get("marginPct", 15)) / 100.0
        over = None
        wx = None
        if grid:   # the existing grid: (1 + margin) x demand within its spare capacity; overload only if nothing else fits
            over = M.var("grid:overload", 0, np.inf, OVERLOAD_COST)
            co = {over: -1.0}
            for j, mw in power_terms.items():
                co[j] = co.get(j, 0.0) + (1 + margin) * mw
            M.add(co, -np.inf, spare)
        elif gen:
            g = M.var("g:generators", 0, 200, bcost(gen), integer=True)
            if gen_fuel["water"] > 0:   # coal (and nuclear) generators take water; fuel generators do not
                wx = M.var("w:water-extractors", 0, 200, bcost("Build_WaterPump_C") + 30 * bcost(tl["pipe"]["class"]) / 2.0, integer=True)
                M.add({wx: 120.0, g: -gen_fuel["water"]}, 0.0, np.inf)
                power_terms[wx] = 20.0
            co = {g: -gen_fuel["perMin"]}
            for a in arcs:
                if a["to"] == "PP-1" and gen_fuel["item"] in a["f"]:
                    co[a["f"][gen_fuel["item"]]] = 1.0
            M.add(co, 0.0, 0.0)
            co = {g: gd["buildings"][gen]["powerProduction"]}
            for j, mw in power_terms.items():
                co[j] = co.get(j, 0.0) - (1 + margin) * mw
            M.add(co, export_mw, np.inf)
        else:
            warnings.append("no power plant planned (no coal generator unlocked or a non-coal generator was asked for): "
                            "plan the supply with power.source 'grid' (tieIn, spareMW)")

        if "--debug" in argv:
            for a in arcs:
                print(a["from"], a["to"], round(a["d"]), {m: round(t, 2) for m, t in a["trip"].items()},
                      {k: round(M.c[j], 1) for k, j in [("belt", next(iter(a.get("nb", {}).values()), None)), ("train_s", a.get("train", (None,))[0]),
                                                       ("train_c", a.get("train", (None, None))[1]), ("truck_s", a.get("truck", (None,))[0])] if j is not None}, file=sys.stderr)
        # --- solve ---
        step = float(base.get("rateStep", 0.25))
        chosen = None
        if T is not None:
            c0 = np.zeros(len(M.names)); c0[T] = -1.0
            if over is not None:   # the highest rate the grid's spare capacity carries
                M.ub[over] = 0.0
            s0 = M.solve(c0)
            if over is not None:
                M.ub[over] = np.inf
            if s0.status not in (0, 1) or s0.x is None:
                print(json.dumps({"error": f"stage 1 (max rate) failed: {s0.message}"})); sys.exit(1)
            chosen = math.floor(float(s0.x[T]) / step + 1e-6) * step
            if chosen <= 0:
                print(json.dumps({"error": f"max rate {s0.x[T]:.3f}/min is below one step"})); sys.exit(1)
            M.lb[T] = M.ub[T] = chosen
            maxrate = float(s0.x[T])
        sol = M.solve()
        if sol.status not in (0, 1) or sol.x is None:
            print(json.dumps({"error": f"master plan infeasible: {sol.message}", "hint": "widen the region, raise the tier or lower the targets"})); sys.exit(1)
        x = sol.x
        val = lambda j: float(x[j])
        changed = False
        for f in factories:
            rate = round(float(sol.x[f["rho"]]), 4)
            if rate <= 1e-6:
                continue
            pth = os.path.join(outdir, "plans", f"{f['id']}.json")
            p = run_solve(f, rate, pth)
            plan_cache[f["id"]] = (rate, p, pth)
            per = p["totals"]["powerMW"] / rate
            if per > f["powerPerUnit"] * 1.02 + 1e-6:   # monotone update (never lowers), so the loop terminates
                f["powerPerUnit"] = per; changed = True
        if not changed:
            break
    # --- report ---
    fails = []   # gate G0
    sp_placed = set((base.get("_sitePlan") or {}).get("placed", []))
    user_pos = lambda sid, p_: isinstance(p_, list) and sid not in sp_placed   # a position from base.json (base.py's site plan moves only its own)
    used_nodes = [n for n in nodes + local_nodes if val(n["b"]) > 0.5 and val(n["e"]) > 1e-6]
    out_sites = []
    hubio = {}
    if not no_hub:
        for a in arcs:
            for i, v in a["f"].items():
                if val(v) > 1e-6:
                    if a["to"] == "HUB":
                        hubio.setdefault(name(i), {"in": 0.0, "out": 0.0})["in"] += val(v)
                    if a["from"] == "HUB":
                        hubio.setdefault(name(i), {"in": 0.0, "out": 0.0})["out"] += val(v)
        for t in targets:
            r = chosen if t["rate"] == "max" else float(t["rate"])
            hubio.setdefault(t["item"], {"in": 0.0, "out": 0.0})["deliver"] = r
        out_sites.append({"id": "HUB", "kind": "storage", "x": hub[0], "y": hub[1], "z": hub[2], **({"fixed": True} if user_pos("HUB", base.get("hub")) else {}),
                          **({"module": base["hubModule"]} if base.get("hubModule") else {}),   # the standard hub module HM-1 (docs/18)
                          "items": {k: {kk: round(vv, 2) for kk, vv in v.items()} for k, v in sorted(hubio.items())}})
    # yards: one standard module (YD-1) per 4 industrial containers: a freight platform (on the train link) unloads into two
    # chains of two containers, mixed loads (the builder takes from any container; a plant's sorted input docks come later)
    cont_cls = "Build_StorageContainerMk2_C" if "Build_StorageContainerMk2_C" in tl["buildings"] else "Build_StorageContainerMk1_C"
    cont_slots = 48 if cont_cls.endswith("Mk2_C") else 24
    buf_min = float(base.get("bufferMin", 60.0))
    for y in yards:
        rec = defaultdict(float)
        for a in arcs:
            if a["to"] == y["id"]:
                for i, v in a["f"].items():
                    rec[name(i)] += val(v)
        shipped = {name(n["item"]): round(val(n["e"]), 2) for o in outposts if o["id"] == y["id"] for n in o["nodes"] if val(n["e"]) > 1e-6}
        cls_of = lambda i: by_name.get(i.lower(), i)
        slots = sum(math.ceil(float(q) / stack(cls_of(i))) for i, q in (y.get("build") or {}).items())
        slots += sum(math.ceil(float(r_) * buf_min / stack(cls_of(i))) for i, r_ in {**(y.get("inputs") or {}), **shipped}.items())
        mods = max(1, math.ceil(slots / (4 * cont_slots)))
        out_sites.append({"id": y["id"], "kind": "yard", "x": y["pos"][0], "y": y["pos"][1], "z": y["pos"][2], "fixed": True, "for": y.get("for"),
                          "via": y.get("via"), "windowMin": y["windowMin"], "build": y.get("build") or {}, "inputs": y.get("inputs") or {}, "ships": shipped,
                          "receives": {k: round(v, 2) for k, v in sorted(rec.items())}, "standard": "YD-1", "modules": mods, "slots": slots,
                          "containers": {"class": cont_cls, "count": 4 * mods, "slotsEach": cont_slots}, "bufferMin": buf_min, "note": y.get("note"), "plan": y.get("plan"),
                          # land: the station (16 m) and one 16 m platform per module along the track, the containers beside it
                          # (room for rail.reservePlatforms platforms: more cars later without moving the yard)
                          "footprint": {"lengthM": 16.0 * (1 + max(mods, int(rail_cfg.get("reservePlatforms", 4)))), "widthM": 24.0, "estimate": True}})
    for n in used_nodes:   # miner and collector by need (growth = room for the next block), clock = e / (rate x purity)
        e = round(val(n["e"]), 2)
        n["miner"], n["clock"] = miner_by_need(e, n["purity"], growth(n["item"]), n["item"])
        ctab, crate = carrier(n["item"])
        n["collector"] = tier_for(ctab, min(e * growth(n["item"]), crate))
        n["minerMW"] = mw_of(n["miner"]) * n["clock"] ** 1.321928

    def node_out(n):
        d = {"id": n["id"], "item": name(n["item"]), "purity": n["purity"], "miner": n["miner"]["tier"], "minerClass": n["miner"]["class"],
             "clock": round(n["clock"], 4), "rate": round(val(n["e"]), 2), "capacity": round(n["miner"]["rate"] * PURITY[n["purity"]], 2),
             "nodeCap": n["cap"], "growth": growth(n["item"]), "x": n["pos"][0], "y": n["pos"][1], "z": n["pos"][2],
             "collectM": round(n["collectM"], 1), "collectorTier": n["collector"]["tier"], "powerMW": round(n["minerMW"], 2),
             **({"fluid": True, "collector": "pipe"} if is_fluid(n["item"]) else {})}
        if n.get("local"):   # mined by the block itself: the "collector" is the belt from the node to the plant's intake
            d.update({"local": True, "handoffM": d["collectM"]})
        elif n.get("pinned"):
            d["pinned"] = True
        return d
    for o in outposts:
        if o.get("source") and o["id"] in yard_ids:   # a yard that ships: reported as the yard below
            continue
        if o.get("source"):
            out_sites.append({"id": o["id"], "kind": "source", "x": o["pos"][0], "y": o["pos"][1], "z": o["pos"][2], "fixed": True,
                              "items": {name(n["item"]): round(val(n["e"]), 2) for n in o["nodes"] if val(n["e"]) > 1e-6},
                              "capacity": {name(n["item"]): n["cap"] for n in o["nodes"]}, "note": o.get("note"), "plan": o.get("plan")})
            continue
        un = [n for n in used_nodes if n.get("outpost") == o["id"]]
        if not un:
            continue
        out_sites.append({"id": o["id"], "kind": "outpost", "x": o["pos"][0], "y": o["pos"][1], "z": o["pos"][2],
                          **({"raisedDock": True} if o.get("raisedDock") else {}),
                          "items": {name(i): round(sum(val(n["e"]) for n in un if n["item"] == i), 2) for i in o["items"] if any(n["item"] == i for n in un)},
                          "nodes": [node_out(n) for n in un]})
    plans = {}
    for f in factories:
        rate = val(f["rho"])
        rate_r = round(rate, 4)
        site = {"id": f["id"], "kind": "production", "item": f["item"], "rate": rate_r, "x": f["pos"][0], "y": f["pos"][1], "z": f["pos"][2],
                "buy": f.get("buy", []), "inputs": {name(i): round(per * rate, 2) for i, per in f["needs"].items()}, "powerMW": round(f["powerPerUnit"] * rate, 1)}
        if user_pos(f["id"], f.get("at")):
            site["fixed"] = True
        v2 = no_hub or len(f["products"]) > 1 or f["external"] or f["local"] or f["waterPU"] > 0 or f["outlets"] or f.get("overflow")
        if v2:   # master plan v2: block scale, every product, the docks, the factory's own nodes and water
            site["scale"] = round(rate / f["nominal"], 4) if f["nominal"] else None
            site["outputs"] = {name(i): round(per * rate, 2) for i, per in f["products"].items()}
            if "machineAisleM" in f:
                site["machineAisleM"] = f["machineAisleM"]
            if no_hub:
                site["delivers"] = {name(i): round(val(d), 2) for i, d in f["dock"].items() if val(d) > 1e-6}
            if f.get("overflow"):
                site["overflow"] = list(f["overflow"])
            if f["outlets"]:
                site["outlets"] = [{"item": name(o_["item"]), "perMin": round(o_["perUnit"] * rate, 2), "to": o_["to"]} for o_ in f["outlets"]]
            if f["external"]:
                decl = f.get("inputs") or {}
                site["external"] = {}
                for i, per in f["external"].items():
                    d = decl.get(name(i)) or {}
                    r_ = per * rate
                    site["external"][name(i)] = {"supply": "external", "rate": round(r_, 2), "declared": d.get("rate"), "stock": d.get("stock"),
                                                 "stockHours": round(d["stock"] / r_ / 60.0, 2) if d.get("stock") and r_ > 1e-9 else None,
                                                 "dock": "input", "note": d.get("note")}
        mw_parts = {}
        if rate > 1e-6:
            _, p, pth = plan_cache[f["id"]]
            site.update({"plan": os.path.relpath(pth, outdir), "machines": p["totals"]["machines"], "powerMW": p["totals"]["powerMW"]})
            plans[f["id"]] = p
            mw_parts["machines"] = p["totals"]["powerMW"]
            # footprint until the plant is laid out: the machines with aisles, x 1.6 for manifolds and docks (siteplan.py)
            area = 1.6 * sum(st["machines"] * (st["footprint"][0] + 4.0) * (st["footprint"][1] + 6.0) for st in p["steps"] if st.get("footprint"))
            if area > 0:
                Lf = max(32.0, math.ceil(math.sqrt(2.0 * area) / 8.0 - 1e-9) * 8.0)
                Wf = max(32.0, math.ceil(area / Lf / 8.0 - 1e-9) * 8.0)
                site["footprint"] = {"lengthM": Lf, "widthM": Wf, "estimated": True,
                                     "note": "estimate from the plan's machines (aisles, x 1.6 for manifolds and docks) until the plant is laid out"}
            if p["totals"].get("powerMaxMW", 0) > p["totals"]["powerMW"] + 0.05:
                site["peakMW"] = p["totals"]["powerMaxMW"]
                warnings.append(f"{f['id']}: variable power: {p['totals']['powerMW']} MW on average, {p['totals']['powerMaxMW']} MW at the peak of the cycle")
        ln = [n for n in used_nodes if n.get("local") == f["id"]]
        if ln:
            site["nodes"] = [node_out(n) for n in ln]
            mw_parts["localMiners"] = round(sum(n["minerMW"] for n in ln), 2)
        if f["waterPU"] > 0 and rate > 1e-6:
            net = f["waterPU"] * rate
            nx = max(1, math.ceil(net / WATER_RATE - 1e-9))
            wclock = net / (nx * WATER_RATE)
            ptab = tl["pipes"]
            pipe_t = tier_for(ptab, net) if ptab else None
            npipe = max(1, math.ceil(net / ptab[-1]["rate"] - 1e-9)) if ptab and net > ptab[-1]["rate"] + 1e-6 else 1
            if not ptab:
                fails.append(f"{f['id']} water: no pipe is unlocked {at_basis}")
            rise = f["wRise"]
            # pumps in series on the main's climb (fluid.pump_chain: the fewest of one tier, each within the head below it)
            chain = FL.pump_chain(tl["pumps"], rise, head0=SOURCE_HEAD)
            pump = chain[0][0] if chain else None
            if chain is None:
                fails.append(f"{f['id']} water: a {rise:.1f} m rise needs a pump and none is unlocked {at_basis}")
            pump_mw = sum(float(gd["buildings"][t["class"]].get("powerConsumption") or 0) for t, _ in chain or [])
            wmw = WATER_MW * nx * wclock ** 1.321928 + pump_mw
            site["water"] = {"source": "extractor", "extractorClass": "Build_WaterPump_C", "extractors": nx, "clock": round(wclock, 4), "perMin": round(net, 2),
                             "at": f["wAt"], "assumedAtSite": f["wAt"] is None, "mainM": round(f["wMainM"], 1), "riseM": round(rise, 1),
                             "pipe": pipe_t["tier"] if pipe_t else None, "pipeClass": pipe_t["class"] if pipe_t else None, "pipes": npipe,
                             "pump": pump["tier"] if pump else None, "pumpClass": pump["class"] if pump else None,
                             **({"pumps": len(chain), "pumpsAtM": [h for _, h in chain]} if chain else {}),
                             "powerMW": round(wmw, 2), "confirmed": bool((f.get("water") or {}).get("confirmed"))}
            mw_parts["water"] = round(wmw, 2)
        if len(mw_parts) > 1:   # the site's power: its machines, its own miners and its water extractors
            site["powerParts"] = mw_parts
            site["powerMW"] = round(sum(mw_parts.values()), 1)
        out_sites.append(site)
    gens = int(round(val(g))) if gen else 0
    if gen:
        out_sites.append({"id": "PP-1", "kind": "power", "x": sites["PP-1"]["pos"][0], "y": sites["PP-1"]["pos"][1], "z": sites["PP-1"]["pos"][2],
                          **({"fixed": True} if user_pos("PP-1", power_cfg.get("site")) else {}),
                          "generator": gen, "generatorName": gd["buildings"][gen].get("displayName", gen), "count": gens, "fuel": name(gen_fuel["item"]), "fuelPerMin": round(gens * gen_fuel["perMin"], 2),
                          "fuelFluid": is_fluid(gen_fuel["item"]), "producedMW": gens * gd["buildings"][gen]["powerProduction"],
                          **({"exportMW": export_mw} if export_mw else {}),
                          "water": {"extractors": int(round(val(wx))), "perMin": gens * gen_fuel["water"], "confirmed": bool(power_cfg.get("waterConfirmed"))} if wx is not None else None})
    links = []
    for a in arcs:
        tot = {i: val(v) for i, v in a["f"].items() if val(v) > 1e-6}
        if not tot:
            continue
        entries = [("belt", tuple(a["items"])), ("pipe", tuple(a["items"]))] + ([("collector", a["collector"])] if a.get("collector") else []) + list(a.get("veh", {}).keys())
        for m, grp in entries:
            its = [{"item": name(i), "rate": round(val(a["y"][(m, i)]), 2)} for i in grp if (m, i) in a["y"] and val(a["y"][(m, i)]) > 1e-6]
            if not its:
                continue
            L = a["d"]
            lk = {"id": f"L-{len(links) + 1:02d}", "from": a["from"], "to": a["to"], "mode": m, "items": its, "straightM": round(L, 1), "dzM": round(a["dz"], 1)}
            bom = {}
            if m == "collector":   # one mixed belt, its tier by the total flow; the hub terminal sorts it
                Lb = L * BELT_DETOUR + abs(a["dz"])
                tot_r = sum(t["rate"] for t in its)
                g = max(growth(by_name[t["item"].lower()]) for t in its)
                bt, cnt = belt_by_need(tot_r, g)
                lk.update({"mode": "belt", "mixed": True, "standard": "collector belt",
                           "belts": [{"item": "mixed", "tier": bt["tier"], "count": cnt, "rate": bt["rate"], "class": bt["class"], "growth": g,
                                      "sizedFor": round(min(tot_r * g, belt_rate), 2)}],
                           "lengthM": round(Lb, 1), "climbM": round(abs(a["dz"]), 1), "units": cnt, "tier": f"{cnt}x{bt['tier']}",
                           "capacity": cnt * bt["rate"], "utilisation": round(tot_r / (cnt * bt["rate"]), 3)})
                bom_of(bt["class"], cnt * Lb / 2.0, bom)
                bom_of("Build_ConveyorPole_C", math.ceil(cnt * Lb / POLE_EVERY), bom)
                bom_of("Build_ConveyorAttachmentMerger_C", len(its), bom)   # one merger per dock along the collector
                lk["powerMW"] = 0.0
            elif m == "belt":   # tier by need: cheapest that carries min(flow x growth, top); parallel only above the top tier
                used_b, per_item = {}, []
                Lb = L * BELT_DETOUR + abs(a["dz"])
                for it in its:
                    g = growth(by_name[it["item"].lower()])
                    bt, cnt = belt_by_need(it["rate"], g)
                    used_b[bt["tier"]] = used_b.get(bt["tier"], 0) + cnt
                    per_item.append({"item": it["item"], "tier": bt["tier"], "count": cnt, "rate": bt["rate"], "class": bt["class"],
                                     "growth": g, "sizedFor": round(min(it["rate"] * g, belt_rate), 2)})
                lk["belts"] = per_item
                n_b = sum(used_b.values())
                cap = sum(n * next(bt["rate"] for bt in belt_tiers if bt["tier"] == t) for t, n in used_b.items())
                lk.update({"lengthM": round(Lb, 1), "climbM": round(abs(a["dz"]), 1), "units": n_b, "tier": "+".join(f"{n}x{t}" for t, n in sorted(used_b.items())),
                           "capacity": cap, "utilisation": round(sum(t["rate"] for t in its) / cap, 3) if cap else None})
                for t, n in used_b.items():
                    bom_of(next(bt["class"] for bt in belt_tiers if bt["tier"] == t), n * Lb / 2.0, bom)
                bom_of("Build_ConveyorPole_C", math.ceil(n_b * Lb / POLE_EVERY), bom)
                lk["powerMW"] = 0.0
            elif m == "pipe":   # tier by need, parallel top-tier pipes above it; pumps in series on the climb, per pipe
                Lp = L * BELT_DETOUR + abs(a["dz"])
                chain = FL.pump_chain(tl["pumps"], max(0.0, a["dz"]), head0=SOURCE_HEAD) or []
                used_p, per_item = {}, []
                for it in its:
                    g = growth(by_name[it["item"].lower()])
                    pt = tier_for(pipe_tiers, min(it["rate"] * g, pipe_rate))
                    cnt = max(1, math.ceil(it["rate"] / pipe_rate - 1e-9)) if it["rate"] > pipe_rate + 1e-6 else 1
                    pt = pipe_tiers[-1] if cnt > 1 else pt
                    used_p[pt["tier"]] = used_p.get(pt["tier"], 0) + cnt
                    per_item.append({"item": it["item"], "tier": pt["tier"], "count": cnt, "rate": pt["rate"], "class": pt["class"],
                                     "growth": g, "sizedFor": round(min(it["rate"] * g, pipe_rate), 2)})
                n_p = sum(used_p.values())
                cap = sum(n * next(pt["rate"] for pt in pipe_tiers if pt["tier"] == t) for t, n in used_p.items())
                lk["pipes"] = per_item
                lk.update({"lengthM": round(Lp, 1), "climbM": round(abs(a["dz"]), 1), "units": n_p, "tier": "+".join(f"{n}x{t}" for t, n in sorted(used_p.items())),
                           "capacity": cap, "utilisation": round(sum(t["rate"] for t in its) / cap, 3) if cap else None,
                           "pumps": [{"tier": t["tier"], "class": t["class"], "atM": h, "count": n_p} for t, h in chain]})
                for t, n in used_p.items():
                    bom_of(next(pt["class"] for pt in pipe_tiers if pt["tier"] == t), n * Lp / 2.0, bom)
                bom_of("Build_PipelineSupport_C", math.ceil(n_p * Lp / POLE_EVERY), bom)
                for t, _ in chain:
                    bom_of(t["class"], n_p, bom)
                lk["powerMW"] = round(n_p * sum(float(gd["buildings"][t["class"]].get("powerConsumption") or 0) for t, _ in chain), 1)
            else:
                rt = a["trip"][m]
                slots = sum(t["rate"] / stack(by_name[t["item"].lower()]) for t in its)
                hub_end = 1 if base.get("hubModule") and "HUB" in (a["from"], a["to"]) else 0   # the hub module builds its own docks (HUB package)
                if m == "truck":
                    v = a["veh"][(m, grp)]["n"]; units = int(round(val(v)))
                    cap_slots = units * TRUCK["slots"] / rt
                    lk.update({"lengthM": round(L * TRUCK["detour"], 1), "units": units, "fuelCoalPerMin": truck_fuel * units,
                               "trip": {"roundTripMin": round(rt, 2), "vehicles": units, "slotsPerTrip": TRUCK["slots"]}})
                    bom_of("Build_TruckStation_C", 2 - hub_end, bom); lk["powerMW"] = 40.0
                elif m == "train":
                    c = a["veh"][(m, grp)]["n"]; units = int(round(val(c)))
                    cap_slots = units * TRAIN["slots"] / rt
                    lk.update({"lengthM": round(L * TRAIN["detour"], 1), "units": units, "trip": {"roundTripMin": round(rt, 2), "trains": 1, "cars": units}})
                    bom_of("Build_TrainStation_C", 0 if trunk else 2 - hub_end, bom); bom_of("Build_TrainDockingStation_C", (2 - hub_end) * units, bom)
                    segs = L * TRAIN["detour"]
                    if not trunk:   # on a trunk the shared network carries the track (masterplan.json "rail")
                        bom_of("Build_RailroadTrack_C", math.ceil(segs / 12.0), bom)
                    for it, q in (("Modular Frame", 5), ("Steel Pipe", 10), ("Steel Beam", 10)):
                        bom[it] = bom.get(it, 0) + q * units
                    lk["powerMW"] = round((0 if trunk else 100) + TRAIN["locoMW"] + 100 * TRAIN["platformDuty"] * units, 1)
                    slope = abs(a["dz"]) / max(1.0, L * TRAIN["detour"])
                    if slope > 1 / 3.375:
                        warnings.append(f"{lk['id']} rail grade {slope:.2f} is steeper than 1:3.4; needs switchbacks or a different route")
                else:
                    d = a["veh"][(m, grp)]["n"]; units = int(round(val(d)))
                    cap_slots = units * DRONE["slots"] / rt
                    lk.update({"lengthM": round(L, 1), "units": units, "trip": {"roundTripMin": round(rt, 2), "drones": units}})
                    bom_of("Build_DroneStation_C", 2 * units, bom); lk["powerMW"] = 200.0 * units
                lk.update({"capacitySlotsPerMin": round(cap_slots, 2), "slotsPerMin": round(slots, 2), "utilisation": round(slots / cap_slots, 3) if cap_slots else None})
                if m != "belt":
                    warnings.append(f"{lk['id']} {m}: vehicle build cost is not in the game data and is not in the BOM") if m != "train" else None
            lk["bom"] = {k: math.ceil(v) for k, v in bom.items()}
            links.append(lk)
    rail_out = None
    if trunk:
        pos_of = {s_["id"]: [s_["x"], s_["y"], s_["z"]] for s_ in out_sites}
        for st in rail_cfg.get("stations", []):   # existing stations (the save) the trunk joins
            at = [float(v) for v in st["at"]] + ([0.0] if len(st["at"]) < 3 else [])
            out_sites.append({"id": st["id"], "kind": "station", "x": at[0], "y": at[1], "z": at[2], "fixed": True,
                              "existing": bool(st.get("existing", True)), "note": st.get("note"), **({"future": True} if st.get("future") else {})})
            pos_of[st["id"]] = at[:3]
        tl_ = [l for l in links if l["mode"] == "train"]
        ends = sorted({l["from"] for l in tl_} | {l["to"] for l in tl_})
        members = ends + [st["id"] for st in rail_cfg.get("stations", []) if st["id"] not in ends]
        if len(members) < 2:
            warnings.append("rail trunk: fewer than two stations (no train link chosen): no network")
        else:   # the network: a minimum spanning tree over the stations (Kruskal), straight segments x the rail detour.
            # rail.existingLinks (lines already built in the save, with their length) come first and cost nothing; then
            # rail.forcedLinks (a spur the plan wants, e.g. the hub's siding to a junction on an existing line); then the
            # shortest links that join the rest
            edges, existing_k, forced = [], set(), {}
            comp = {m_: m_ for m_ in members}

            def root(x):
                while comp[x] != x:
                    comp[x] = comp[comp[x]]; x = comp[x]
                return x

            def join(a_, b_, d_):
                if root(a_) == root(b_):
                    return False
                comp[root(a_)] = root(b_); edges.append((a_, b_, d_)); return True
            for ex in rail_cfg.get("existingLinks", []):
                if ex["from"] in comp and ex["to"] in comp and join(ex["from"], ex["to"], float(ex.get("lengthM") or dist(pos_of[ex["from"]], pos_of[ex["to"]]) * TRAIN["detour"]) / TRAIN["detour"]):
                    existing_k.add(len(edges) - 1)
            for fl_ in rail_cfg.get("forcedLinks", []):
                if fl_["from"] in comp and fl_["to"] in comp and join(fl_["from"], fl_["to"], dist(pos_of[fl_["from"]], pos_of[fl_["to"]])):
                    forced[len(edges) - 1] = fl_
            for d_, a_, b_ in sorted((dist(pos_of[a_], pos_of[b_]), a_, b_) for i_, a_ in enumerate(members) for b_ in members[i_ + 1:]):
                join(a_, b_, d_)
            adj = defaultdict(list)
            for k, (a_, b_, d_) in enumerate(edges):
                adj[a_].append((b_, k)); adj[b_].append((a_, k))

            def tree_path(a_, b_):
                prev, todo = {a_: None}, [a_]
                while todo:
                    u = todo.pop()
                    for v, k in adj[u]:
                        if v not in prev:
                            prev[v] = (u, k); todo.append(v)
                ks, v = [], b_
                while prev.get(v):
                    v, k = prev[v]; ks.append(k)
                return ks[::-1]
            double = bool(rail_cfg.get("double", True))
            block_m = float(rail_cfg.get("blockM", 400.0))
            sig_ok = "Build_RailroadBlockSignal_C" in tl["buildings"]
            if not sig_ok:
                warnings.append(f"rail trunk: block signals are not unlocked {at_basis} (Railway Signalling): one train per line until then")
            rbom, segs_out, n_sig = {}, [], 0
            existing_st = {st["id"] for st in rail_cfg.get("stations", []) if st.get("existing", True) and not st.get("future")}
            existing_st |= set(rail_cfg.get("existingSites", []))   # sites whose station is already built (the hub at TRS3)
            # scalable network (principle 8): the tree spans every station, today's and future ones ("future": true), so the
            # corridors are reserved; only the segments today's stations need are built and costed now
            future_st = {st["id"] for st in rail_cfg.get("stations", []) if st.get("future")}
            active = [m_ for m_ in members if m_ not in future_st]
            build_k = set()
            for m2 in active[1:]:
                build_k |= set(tree_path(active[0], m2))
            new_st = []
            # routes on the terrain (route.py, the viewer run's approximate terrain): the forced spurs, and every built
            # segment with rail.route "all"; a route's length replaces the straight estimate
            G_ = None
            ex_dir_ = opt(argv, "--existing", None)
            if ex_dir_ and os.path.exists(os.path.join(ex_dir_, "terrain.json")) and (forced or rail_cfg.get("route") == "all"):
                import ground as GR_
                G_ = GR_.Ground(ex_dir_)
            routed = {}
            for k, (a_, b_, d_) in enumerate(edges):
                if G_ is None or k in existing_k or k not in build_k or not (k in forced or rail_cfg.get("route") == "all"):
                    continue
                import route as RT_
                f_ = dict(forced.get(k, {}))
                for e_, sid_ in (("from", a_), ("to", b_)):   # "toAt": "module": the hub module's rail entry (the siding's open end) and its direction
                    if f_.get(e_ + "At") == "module":
                        import hub as HB_
                        ms_ = next((s for s in out_sites if s["id"] == sid_ and s.get("module")), None)
                        if ms_ is None:
                            raise SystemExit(f"rail.forcedLinks: {sid_} has no hub module for {e_}At: module")
                        g_ = HB_.geometry(ms_); f_[e_ + "At"] = g_["railEntry"]; f_.setdefault(e_ + "Dir", g_["railDir"])
                        fl_ = forced[k]; fl_[e_ + "AtResolved"] = [round(v, 1) for v in g_["railEntry"]]
                pa = [float(v) for v in f_.get("fromAt", pos_of[a_])]; pb = [float(v) for v in f_.get("toAt", pos_of[b_])]
                import hub as HB_
                # the hub modules' pads (a spur enters a siding only at its open end, never across the apron) and a second module's plot
                xb_ = [(e["x0"], e["y0"], e["x1"], e["y1"]) for s in out_sites if s.get("module") for g0_ in [HB_.geometry(s)]
                       for e in [g0_["pad"], g0_.get("expansion")] if e]
                grade_ = float(rail_cfg.get("maxGrade", 0.10))
                radius_ = float(rail_cfg.get("minRadiusM", 40.0))
                if "alignment" in f_:
                    r_ = RT_.alignment(G_, pa, pb, f_["alignment"], grade_, float(f_.get("radiusM", radius_)), boxes=xb_)
                else:
                    r_ = RT_.route(G_, pa, pb, grade=grade_, cell=8.0, radius=radius_,
                                   a_dir=f_.get("fromDir"), b_dir=f_.get("toDir"), lead=float(f_.get("leadM", 24.0)), boxes=xb_, via=f_.get("via") or ())
                if "points" not in r_:
                    warnings.append(f"R-{k + 1:02d} {a_}-{b_}: {r_['error']}; the straight estimate is kept")
                    continue
                routed[k] = r_
                if r_["minClearM"] < -0.5:
                    warnings.append(f"R-{k + 1:02d} {a_}-{b_}: the routed track dips {-r_['minClearM']:.1f} m below the ground (approximate terrain)")
                if (r_.get("minRadiusM") or 1e9) < 20.0:
                    warnings.append(f"R-{k + 1:02d} {a_}-{b_}: tightest curve {r_['minRadiusM']} m radius (trains need about 20 m)")
                if (r_.get("steepestGrade") or 0.0) > float(rail_cfg.get("maxGrade", 0.10)) + 0.005:
                    warnings.append(f"R-{k + 1:02d} {a_}-{b_}: {r_['steepestGrade']:.0%} at its steepest, above rail.maxGrade {float(rail_cfg.get('maxGrade', 0.10)):.0%} "
                                    f"(a climb of {r_['climbM']:g} m needs at least {abs(r_['climbM']) / float(rail_cfg.get('maxGrade', 0.10)):.0f} m of track)")
            for k, (a_, b_, d_) in enumerate(edges):
                Lr = routed[k]["lengthM"] if k in routed else d_ * TRAIN["detour"]
                if k in existing_k:   # a line the save already has: no track, no cost
                    ex = next((e for e in rail_cfg.get("existingLinks", []) if {e["from"], e["to"]} == {a_, b_}), {})
                    segs_out.append({"id": f"R-{k + 1:02d}", "from": a_, "to": b_, "mode": "rail", "items": [], "straightM": round(dist(pos_of[a_], pos_of[b_]), 1),
                                     "lengthM": round(Lr, 1), "dzM": round(pos_of[b_][2] - pos_of[a_][2], 1), "tracks": int(ex.get("tracks", 1)), "signals": 0,
                                     "powerMW": 0.0, "newStations": [], "existing": True, "note": ex.get("note"),
                                     "points": ex.get("points") or [[round(v, 1) for v in pos_of[a_]], [round(v, 1) for v in pos_of[b_]]], "bom": {}})
                    continue
                if k not in build_k:   # a reserved corridor to a future station: planned, not built
                    segs_out.append({"id": f"R-{k + 1:02d}", "from": a_, "to": b_, "mode": "rail", "items": [], "straightM": round(d_, 1), "lengthM": round(Lr, 1),
                                     "dzM": round(pos_of[b_][2] - pos_of[a_][2], 1), "tracks": 2 if double else 1, "signals": 0, "powerMW": 0.0, "newStations": [],
                                     "future": True, "points": [[round(v, 1) for v in pos_of[a_]], [round(v, 1) for v in pos_of[b_]]], "bom": {}})
                    continue
                sbom = bom_of("Build_RailroadTrack_C", math.ceil(Lr * (2 if double else 1) / 12.0))
                here = [x for x in (a_, b_) if x not in existing_st and x not in future_st and x not in new_st]
                if here:
                    bom_of("Build_TrainStation_C", len([x for x in here if not (x == "HUB" and base.get("hubModule"))]), sbom); new_st += here   # the hub module's station is in the HUB package
                ns = (2 * max(1, math.ceil(Lr / block_m)) * (1 if double else 2)) if sig_ok else 0   # each track, both ends of every block
                if ns:
                    bom_of("Build_RailroadBlockSignal_C", ns, sbom)
                n_sig += ns
                for kk, v in sbom.items():
                    rbom[kk] = rbom.get(kk, 0) + v
                dz_ = pos_of[b_][2] - pos_of[a_][2]
                if abs(dz_) / max(1.0, Lr) > 1 / 3.375:
                    warnings.append(f"R-{k + 1:02d} rail grade {abs(dz_) / Lr:.2f} is steeper than 1:3.4; needs switchbacks or a different route")
                rr_ = routed.get(k)
                segs_out.append({"id": f"R-{k + 1:02d}", "from": a_, "to": b_, "mode": "rail", "items": [], "straightM": round(d_, 1), "lengthM": round(Lr, 1),
                                 "dzM": round(dz_, 1), "tracks": 2 if double else 1, "signals": ns, "powerMW": 50.0 * len(here), "newStations": here,
                                 "points": [p_[:3] for p_ in rr_["points"]] if rr_ else [[round(v, 1) for v in pos_of[a_]], [round(v, 1) for v in pos_of[b_]]],
                                 **({"route": {kk: v for kk, v in rr_.items() if kk != "points"}, "ground": [p_[3] for p_ in rr_["points"]],
                                     **({"forced": forced[k].get("note") or True} if k in forced else {})} if rr_ else {}),
                                 "bom": {kk: math.ceil(v) for kk, v in sbom.items()}})
            segs_out_len = {int(sg["id"][2:]) - 1: sg["lengthM"] for sg in segs_out}
            for l in tl_:   # each train runs along the tree: its length, round trip and cars from the path
                ks = tree_path(l["from"], l["to"])
                Lp_ = sum(segs_out_len.get(k, edges[k][2] * TRAIN["detour"]) for k in ks)
                rt = (2 * Lp_ / TRAIN["speed"] + 2 * TRAIN["dockS"]) / 60.0 + TRAIN["accelMin"]
                need = math.ceil(l["slotsPerMin"] / (TRAIN["util"] * TRAIN["slots"] / rt) - 1e-9) if l.get("slotsPerMin") else l["units"]
                if need > l["units"]:
                    extra = min(need, TRAIN["maxCars"]) - l["units"]
                    if extra > 0:
                        for kk, v in bom_of("Build_TrainDockingStation_C", 2 * extra).items():
                            l["bom"][kk] = l["bom"].get(kk, 0) + math.ceil(v)
                        l["units"] += extra
                    if need > TRAIN["maxCars"]:
                        warnings.append(f"{l['id']}: {need} cars needed on the trunk path ({Lp_:.0f} m), more than {TRAIN['maxCars']}: run a second train")
                cap = l["units"] * TRAIN["slots"] / rt
                l.update({"lengthM": round(Lp_, 1), "via": [segs_out[k]["id"] for k in ks], "trip": {"roundTripMin": round(rt, 2), "trains": 1, "cars": l["units"]},
                          "capacitySlotsPerMin": round(cap, 2), "utilisation": round(l["slotsPerMin"] / cap, 3) if cap and l.get("slotsPerMin") else None})
            for sg in segs_out:   # the save's single-track lines that today's trains use
                if sg.get("existing") and sg["tracks"] < (2 if double else 1) and any(sg["id"] in (l.get("via") or []) for l in tl_):
                    warnings.append(f"{sg['id']} {sg['from']}-{sg['to']} is the save's single track: one train at a time on it until a second track is laid")
            # shared trains: small flows ride one train along the tree (a milk run), as long as it needs at most maxCars cars;
            # a route's round trip covers the union of its links' segments, with a stop at each of its stations
            seg_len = {k: segs_out_len.get(k, edges[k][2] * TRAIN["detour"]) for k in range(len(edges))}

            def route_need(segs, stops, dirs):
                """Round trip and cars. A freight platform either loads or unloads, so a car cannot drop one load and take another
                at the same stop: each car serves one direction (an unload and a load platform at each end), and a route needs
                the cars of its outbound plus its return loads. The train still runs loaded both ways (principle 5)."""
                rt = (2 * sum(seg_len[k] for k in segs) / TRAIN["speed"] + len(stops) * TRAIN["dockS"]) / 60.0 + TRAIN["accelMin"] * len(stops) / 2.0
                per = TRAIN["util"] * TRAIN["slots"] / rt
                return rt, max(1, sum(math.ceil(v / per - 1e-9) for v in dirs.values() if v > 1e-9))
            routes = []
            for l in sorted(tl_, key=lambda l: -l["lengthM"]):
                ks, st, sl = set(tree_path(l["from"], l["to"])), {l["from"], l["to"]}, l.get("slotsPerMin") or 0.0
                dr = "out" if l["from"] == "HUB" else "in"
                best = None
                for r in routes:
                    both = dict(r["dir"]); both[dr] += sl
                    rt, cars = route_need(r["segs"] | ks, r["stops"] | st, both)
                    if cars <= TRAIN["maxCars"] and (best is None or rt < best[1]):
                        best = (r, rt, cars)
                if best:
                    r = best[0]; r["links"].append(l); r["segs"] |= ks; r["stops"] |= st; r["dir"][dr] += sl; r["slots"] = sum(r["dir"].values())
                else:
                    routes.append({"links": [l], "segs": set(ks), "stops": set(st), "dir": {"in": 0.0, "out": 0.0, dr: sl}, "slots": sl})
            for r in routes:
                r["slots"] = sum(r["dir"].values())
            trains = []
            for k, r in enumerate(routes):
                rt, cars = route_need(r["segs"], r["stops"], r["dir"])
                tid = f"T-{k + 1}"
                for j, l in enumerate(r["links"]):   # platforms at both ends of each link (its own cars); the locomotive once per train
                    l["trip"] = {"roundTripMin": round(rt, 2), "train": tid, "carsOnTrain": cars, "sharedWith": [x["id"] for x in r["links"] if x is not l]}
                    l["capacitySlotsPerMin"] = round(cars * TRAIN["slots"] / rt, 2)
                    l["utilisation"] = round(r["slots"] / (cars * TRAIN["slots"] / rt), 3)
                    l["powerMW"] = round(100 * TRAIN["platformDuty"] * l["units"] + (TRAIN["locoMW"] if j == 0 else 0.0), 1)
                trains.append({"id": tid, "links": [l["id"] for l in r["links"]], "cars": cars, "roundTripMin": round(rt, 2),
                               "stops": sorted(r["stops"]), "slotsPerMin": round(r["slots"], 2),
                               "slotsPerMinByDirection": {"fromHub": round(r["dir"]["out"], 2), "toHub": round(r["dir"]["in"], 2)}})
            # capacity (scalability): with block signals a track takes a train every headway (a block plus the longest train);
            # without, one train per track between two stations. A station track takes a train every dock time plus the
            # approach. Room for more trains = capacity / planned; more goods first means more cars, then more trains.
            train_len = 16.0 * (1 + TRAIN["maxCars"])
            hw_sig = (block_m + train_len) / TRAIN["speed"] + 10.0
            st_cap = 3600.0 / (TRAIN["dockS"] + 60.0)
            st_tph, heads = defaultdict(float), []
            for tr, r in zip(trains, routes):
                for stop in r["stops"]:   # (not x: x holds the solution)
                    st_tph[stop] += 60.0 / tr["roundTripMin"]
            for sg in segs_out:
                if sg.get("future"):
                    continue
                k = int(sg["id"][2:]) - 1
                tph = sum(60.0 / tr["roundTripMin"] for tr, r in zip(trains, routes) if k in r["segs"])
                cap = 3600.0 / (hw_sig if sig_ok else sg["lengthM"] / TRAIN["speed"] + TRAIN["dockS"]) * (1.0 if double else 0.5)
                sg["capacity"] = {"trainsPerHour": round(cap, 1), "plannedTrainsPerHour": round(tph, 2), "roomX": round(cap / tph, 1) if tph else None}
                if tph:
                    heads.append(cap / tph)
            reserve = int(rail_cfg.get("reservePlatforms", 4))
            cap_out = {"segmentRoomX": round(min(heads), 1) if heads else None, "signals": sig_ok, "stationTrainsPerHourPerTrack": round(st_cap, 1),
                       "stations": {x: {"plannedTrainsPerHour": round(v, 2), "roomX": round(st_cap / v, 1)} for x, v in sorted(st_tph.items())},
                       "reservePlatforms": reserve, "maxCarsPerTrain": TRAIN["maxCars"],
                       "note": "estimate: straight segments, 25 m/s, 27 s dock; grow by adding cars (up to the reserved platforms), then trains (block signals)"}
            if heads and min(heads) < 2.0:
                warnings.append(f"rail trunk: a segment runs at more than half its train capacity (room {min(heads):.1f}x): plan a parallel line or shorter blocks")
            links += segs_out
            rail_out = {"network": "trunk", "trains": trains, "double": double, "capacity": cap_out, "lengthM": round(sum(sg["lengthM"] for sg in segs_out), 1), "newTrackM": round(sum(sg["lengthM"] for sg in segs_out if not sg.get("existing") and not sg.get("future")), 1), "segments": len(segs_out),
                        "stations": members, "newStations": new_st, "futureStations": sorted(future_st), "signals": n_sig, "blockM": block_m, "bom": {kk: math.ceil(v) for kk, v in rbom.items()},
                        "note": "a spanning tree over the stations: the save's lines (existing), forced spurs and straight segments; segments with a route "
                                "follow the approximate terrain (route.py), the rest are straight estimates laid by hand"}
    # truck roads (docs/18), routed on the terrain like the rail spurs (route.py): from a hub module's road exit (the
    # district road's west end) to the far site, around the save's buildings and the plan's own sites, never below the
    # ground and within roads.maxGrade. Every rail, belt or pipe the road crosses is listed: a bridge or a flyover there.
    # collector lines (docs/18): one belt from a source plant to the hub. It starts at the plant's far dock and passes every
    # dock (each merges onto it: a merger per dock), then the docks of the sources that join it, to the head (collectorAt),
    # and on to the hub. base.json sources[].collector: {"docks": [{at, items, tag}] (studies/source-docks.mjs), "joins": [ids]}
    hub_c = {s["id"] for s in out_sites if s.get("module")} or {"HUB"}
    S_c = {s["id"]: s for s in out_sites}
    for src_c in [s for s in base.get("sources", []) if (s.get("collector") or {}).get("docks")]:
        cc = src_c["collector"]
        main = next((l for l in links if l["mode"] == "belt" and l["from"] == src_c["id"] and l["to"] in hub_c), None)
        if main is None:
            warnings.append(f"collector {src_c['id']}: no belt from {src_c['id']} to the hub; its collector line is not planned")
            continue
        joined, own_rate = [], {i["item"]: i["rate"] for i in main["items"]}
        for jid in cc.get("joins", []):
            jl = next((l for l in links if l["mode"] == "belt" and l["from"] == jid and l["to"] == main["to"]), None)
            if jl is None:
                warnings.append(f"collector {src_c['id']}: {jid} sends no belt to {main['to']}, nothing to join")
                continue
            for it in jl["items"]:
                same = next((i for i in main["items"] if i["item"] == it["item"]), None)
                if same:
                    same["rate"] = round(same["rate"] + it["rate"], 2)
                else:
                    main["items"].append(dict(it))
            js = S_c.get(jid) or {}
            joined.append({"source": jid, "at": [js.get("x"), js.get("y"), js.get("z")], "items": [i["item"] for i in jl["items"]], "replaces": jl["id"],
                           "rates": {i["item"]: i["rate"] for i in jl["items"]}})
            links.remove(jl)
        docks = [dict(d, source=src_c["id"]) for d in cc["docks"] if d.get("at")]
        docks += [{"at": j["at"], "items": j["items"], "tag": j["source"], "kind": f"the output dock of {j['source']} (joins here; was {j['replaces']})", "source": j["source"],
                   "rates": j["rates"]} for j in joined if None not in j["at"]]
        head = [float(v) for v in (src_c.get("collectorAt") or src_c["at"])]
        order, todo, cur = [], list(docks), head   # from the head back, nearest first: the line starts at the last dock found
        while todo:
            d_ = min(todo, key=lambda d: math.dist(d["at"][:2], cur[:2]))
            order.append(d_); todo.remove(d_); cur = d_["at"]
        order.reverse()
        seq_len = lambda o: sum(math.dist(a_["at"][:2], b_["at"][:2]) for a_, b_ in zip(o, o[1:])) + (math.dist(o[-1]["at"][:2], head[:2]) if o else 0.0)
        better = True
        while better and len(order) > 2:   # 2-opt on the open path that ends at the head
            better = False
            for i_ in range(len(order) - 1):
                for j_ in range(i_ + 1, len(order)):
                    o2 = order[:i_] + order[i_:j_ + 1][::-1] + order[j_ + 1:]
                    if seq_len(o2) < seq_len(order) - 0.5:
                        order, better = o2, True
        load = 0.0
        for d_ in order:   # each dock adds what its own source ships of its items
            rates_ = d_.pop("rates", None) or own_rate
            d_["adds"] = {it: rates_.get(it, 0.0) for it in d_["items"]}
            load += sum(d_["adds"].values()); d_["loadAfter"] = round(load, 2)
        pts = [d_["at"] for d_ in order] + [head]
        Lc = sum(math.dist(pts[i][:2], pts[i + 1][:2]) * BELT_DETOUR + abs(pts[i + 1][2] - pts[i][2]) for i in range(len(pts) - 1))
        tot_c = sum(i["rate"] for i in main["items"])
        g_c = max(growth(by_name[i["item"].lower()]) for i in main["items"])
        bt_c, n_c = belt_by_need(tot_c, g_c)
        Lm = float(main.get("lengthM") or 0.0)
        bom_m = {}
        bom_of(bt_c["class"], n_c * Lm / 2.0, bom_m); bom_of("Build_ConveyorPole_C", math.ceil(n_c * Lm / POLE_EVERY), bom_m)
        bom_l = {}
        bom_of(bt_c["class"], n_c * Lc / 2.0, bom_l); bom_of("Build_ConveyorPole_C", math.ceil(n_c * Lc / POLE_EVERY), bom_l)
        bom_of("Build_ConveyorAttachmentMerger_C", len(order), bom_l)
        main.update({"tier": f"{n_c}x{bt_c['tier']}", "units": n_c, "capacity": n_c * bt_c["rate"], "utilisation": round(tot_c / (n_c * bt_c["rate"]), 3),
                     "belts": [{"item": "mixed", "tier": bt_c["tier"], "count": n_c, "rate": bt_c["rate"], "class": bt_c["class"], "growth": g_c,
                                "sizedFor": round(min(tot_c * g_c, belt_rate), 2)}],
                     "bom": {k: math.ceil(v) for k, v in bom_m.items()},
                     "collector": {"head": head, "docks": order, "points": pts, "lengthM": round(Lc, 1), "mergers": len(order), "joins": joined,
                                   "bom": {k: math.ceil(v) for k, v in bom_l.items()},
                                   "note": "inside the plant: one belt past every dock, a merger at each, laid by hand on poles above the floors; "
                                           "straight estimates between the docks (x1.15) plus the climbs"}})
        for j in joined:
            warnings.append(f"collector {src_c['id']}: {j['source']}'s belt to {main['to']} ({j['replaces']}) joins {main['id']} at its dock; one belt into the hub")
    ex_dir_r = opt(argv, "--existing", None)
    trucks_ = [l for l in links if l["mode"] == "truck"]
    rcfg = base.get("roads") or {}
    bcfg = base.get("beltRoutes") or {}
    hub_ids = {s["id"] for s in out_sites if s.get("module")}
    belts_ = [l for l in links if l["mode"] == "belt" and (bcfg.get("route") == "all" or hub_ids & {l["from"], l["to"]})]
    if (trucks_ or belts_) and ex_dir_r and os.path.exists(os.path.join(ex_dir_r, "terrain.json")):
        import ground as GR_
        import route as RT_
        import hub as HB_
        Gb = GR_.Ground(ex_dir_r)
        Sb = {s["id"]: s for s in out_sites}
        gb = {s["id"]: HB_.geometry(s) for s in out_sites if s.get("module")}
        rails_b = [(f"{l['id']} ({'the save' + chr(39) + 's rail line' if l.get('existing') else 'reserved rail corridor' if l.get('future') else 'planned rail line'})",
                    [q[:2] for q in l["points"]]) for l in links if l["mode"] == "rail" and l.get("points")]
        # belts into a hub module (the collector belts; every belt with beltRoutes.route "all"): routed on the terrain, on
        # conveyor poles where they stand above the ground, never through it; they enter the module's west wall heading east
        for l in belts_:
            if l["from"] not in Sb or l["to"] not in Sb:
                continue
            end_b = lambda sid: ([gb[sid]["beltIn"][0], gb[sid]["beltIn"][1], gb[sid]["beltIn"][2] + 5.0], gb[sid]["beltDir"]) if sid in gb else ([Sb[sid]["x"], Sb[sid]["y"], Sb[sid]["z"]], None)
            (pa, da), (pb, db) = end_b(l["from"]), end_b(l["to"])
            src_ = next((s for s in base.get("sources", []) if s.get("id") == l["from"] and s.get("collectorAt")), None)
            if src_:   # a source's collector head: where its docks' belts merge, at its edge (base.json sources[].collectorAt)
                pa = [float(v) for v in src_["collectorAt"]]
            boxes_b = []
            for s in out_sites:
                if s["id"] in gb:
                    g_ = gb[s["id"]]["pad"]; boxes_b.append((g_["x0"], g_["y0"], g_["x1"], g_["y1"]))
                    e_ = gb[s["id"]].get("expansion")
                    if e_:
                        boxes_b.append((e_["x0"], e_["y0"], e_["x1"], e_["y1"]))
                elif s["id"] not in (l["from"], l["to"]) and (s.get("footprint") or {}).get("lengthM") and s["kind"] in ("production", "yard", "power"):
                    fp = s["footprint"]; boxes_b.append((s["x"] - fp["lengthM"] / 2, s["y"] - fp["widthM"] / 2, s["x"] + fp["lengthM"] / 2, s["y"] + fp["widthM"] / 2))
            r_ = RT_.route(Gb, pa, pb, grade=float(bcfg.get("maxGrade", 0.35)), cell=8.0, radius=float(bcfg.get("minRadiusM", 4.0)),
                           a_dir=da, b_dir=db, lead=24.0, boxes=boxes_b, lines=rails_b)
            if "points" not in r_:
                warnings.append(f"{l['id']} belt {l['from']}-{l['to']}: {r_['error']}; the straight estimate is kept")
                continue
            for c_ in r_["crossList"]:
                c_["kind"] = "rail" if "rail" in c_["with"] else "belt or pipe" if any(w in c_["with"] for w in ("belt", "pipe")) else "other"
            cl_ = []
            for c_ in r_["crossList"]:
                if not any((d_["with"] == c_["with"] or d_["kind"] == c_["kind"] == "rail") and math.dist(d_["at"][:2], c_["at"][:2]) < 60.0 for d_ in cl_):
                    cl_.append(c_)
            L_old = float(l.get("lengthM") or 1.0)
            Lr = round(r_["lengthM"] + abs(pb[2] - pa[2]) * 0.0, 1)
            l.update({"lengthM": Lr, "points": [q[:3] for q in r_["points"]], "ground": [q[3] for q in r_["points"]],
                      "route": {k: v for k, v in r_.items() if k not in ("points", "crossList")}, "crossings": cl_,
                      "bom": {k: math.ceil(v * Lr / L_old) for k, v in (l.get("bom") or {}).items()}})
            if r_["minClearM"] < -0.5:
                warnings.append(f"{l['id']} belt: dips {-r_['minClearM']:.1f} m below the ground (approximate terrain)")
            for c_ in cl_:
                how = {"rail": "the belt over the track on conveyor poles (about 8 m clear for trains)",
                       "belt or pipe": "over or under it on poles or lifts"}.get(c_["kind"], "over or under it")
                warnings.append(f"{l['id']} belt crosses {c_['with']} at ({c_['at'][0]:.0f}, {c_['at'][1]:.0f}): {how}")
    if trucks_ and ex_dir_r and os.path.exists(os.path.join(ex_dir_r, "terrain.json")) and rcfg.get("route", True):
        import ground as GR_
        import route as RT_
        import hub as HB_
        Gr = GR_.Ground(ex_dir_r)
        S_ = {s["id"]: s for s in out_sites}
        geo = {s["id"]: HB_.geometry(s) for s in out_sites if s.get("module")}
        def box_of(s):
            if s["id"] in geo:
                g_ = geo[s["id"]]["pad"]; return (g_["x0"], g_["y0"], g_["x1"], g_["y1"])
            fp = s.get("footprint") or {}
            if fp.get("lengthM") and s["kind"] in ("production", "yard", "power"):
                return (s["x"] - fp["lengthM"] / 2, s["y"] - fp["widthM"] / 2, s["x"] + fp["lengthM"] / 2, s["y"] + fp["widthM"] / 2)
            return None
        end_of = lambda sid: (geo[sid]["roadExit"], geo[sid]["roadDir"]) if sid in geo else ([S_[sid]["x"], S_[sid]["y"], S_[sid]["z"]], None)
        cross_ = []
        for l in links:
            if l["mode"] == "rail" and l.get("points"):
                kind_ = "the save's rail line" if l.get("existing") else "reserved rail corridor" if l.get("future") else "planned rail line"
                cross_.append((f"{l['id']} ({kind_})",
                               [q[:2] for q in l["points"]]))
            elif l["mode"] in ("belt", "pipe") and l["from"] in S_ and l["to"] in S_:
                ends_ = [q[:2] for q in l["points"]] if l.get("points") else \
                        [geo[x]["beltIn"][:2] if x in geo else [S_[x]["x"], S_[x]["y"]] for x in (l["from"], l["to"])]
                cross_.append((f"{l['id']} (planned {l['mode']})", ends_))
        slab = next((c for c in ("Build_Foundation_Concrete_8x1_C", "Build_Foundation_8x1_01_C") if c in tl["buildings"]), None)
        for l in trucks_:
            if l["from"] not in S_ or l["to"] not in S_:
                continue
            (pa, da), (pb, db) = end_of(l["from"]), end_of(l["to"])
            boxes_ = [b_ for s in out_sites if s["id"] not in (l["from"], l["to"]) for b_ in [box_of(s)] if b_] + \
                     [(e_["x0"], e_["y0"], e_["x1"], e_["y1"]) for g0_ in geo.values() for e_ in [g0_.get("expansion")] if e_]
            boxes_ += [box_of(S_[x]) for x in (l["from"], l["to"]) if x in geo]   # a hub's own pad: the road leaves it at the exit
            r_ = RT_.route(Gr, pa, pb, grade=float(rcfg.get("maxGrade", 0.15)), cell=8.0, radius=float(rcfg.get("minRadiusM", 12.0)),
                           a_dir=da, b_dir=db, lead=16.0, boxes=boxes_, lines=cross_, depth_cost=float(rcfg.get("gorgeCost", 1.0)))
            if "points" not in r_:
                warnings.append(f"{l['id']} truck road {l['from']}-{l['to']}: {r_['error']}; the straight estimate is kept")
                continue
            cl_ = []   # one entry per crossing: the plan's copy of a save line and the save's own track are the same crossing
            for c_ in r_["crossList"]:
                c_["kind"] = "rail" if "rail" in c_["with"] else "belt or pipe" if any(w in c_["with"] for w in ("belt", "pipe")) else "other"
                if any((d_["with"] == c_["with"] or d_["kind"] == c_["kind"] == "rail") and math.dist(d_["at"][:2], c_["at"][:2]) < 60.0 for d_ in cl_):
                    continue
                cl_.append(c_)
            r_["crossList"] = cl_
            Lr = r_["lengthM"]
            rt = (2 * Lr / TRUCK["speed"] + 2 * TRUCK["dockS"]) / 60.0
            cap = l.get("units", 1) * TRUCK["slots"] / rt
            l.update({"lengthM": Lr, "points": [q[:3] for q in r_["points"]], "ground": [q[3] for q in r_["points"]],
                      "route": {k: v for k, v in r_.items() if k not in ("points", "crossList")}, "crossings": r_["crossList"],
                      "trip": {**(l.get("trip") or {}), "roundTripMin": round(rt, 2)}, "capacitySlotsPerMin": round(cap, 2),
                      "utilisation": round(l.get("slotsPerMin", 0.0) / cap, 3) if cap else None})
            if slab:   # the road: one 8 m lane of 1 m foundations along the route (two lanes when more trucks share it)
                lanes = 2 if l.get("units", 1) > 1 else 1
                l["bom"] = {k: math.ceil(v) for k, v in bom_of(slab, lanes * math.ceil(Lr / 8.0), dict(l.get("bom") or {})).items()}
                l["road"] = {"lanes": lanes, "widthM": 8.0 * lanes, "foundations": lanes * math.ceil(Lr / 8.0), "class": slab}
            if r_["minClearM"] < -0.5:
                warnings.append(f"{l['id']} truck road: dips {-r_['minClearM']:.1f} m below the ground (approximate terrain)")
            for c_ in r_["crossList"]:
                how = {"rail": "a road bridge over the track (or the track over the road)",
                       "belt or pipe": "the belt or pipe over the road on supports (5 m clear for trucks), or the road over it"}.get(c_["kind"], "pass over or under it")
                warnings.append(f"{l['id']} truck road crosses {c_['with']} at ({c_['at'][0]:.0f}, {c_['at'][1]:.0f}): {how}")
    import hub as HB_x
    for s in out_sites:   # a second module's reserved plot: nothing of this plan may cross it
        e_ = HB_x.geometry(s).get("expansion") if s.get("module") else None
        if not e_:
            continue
        for l in links:
            pts_ = [q for q in (l.get("points") or []) if e_["x0"] + 1 < q[0] < e_["x1"] - 1 and e_["y0"] + 1 < q[1] < e_["y1"] - 1]
            if pts_ and not l.get("existing"):
                warnings.append(f"{l['id']} crosses the plot reserved for {s['id']}'s second module (HM-1 #2, x {e_['x0']:.0f}..{e_['x1']:.0f}, "
                                f"y {e_['y0']:.0f}..{e_['y1']:.0f}) near ({pts_[0][0]:.0f}, {pts_[0][1]:.0f}): re-route it before #2 is built")
    for l in links:   # a collector line's materials (the belt inside the plant, poles, mergers) go with its link
        if l.get("collector") and not l["collector"].get("inBom"):
            for k, v in l["collector"]["bom"].items():
                l["bom"][k] = l["bom"].get(k, 0) + v
            l["collector"]["inBom"] = True
    biomes = load_biomes(gdfile)
    for s in out_sites:
        s["biome"] = biome_at(biomes, s["x"], s["y"])
    # power
    dem = {f["id"]: round(val(f["rho"]) * f["powerPerUnit"], 1) for f in factories}
    for s in out_sites:
        if s["kind"] == "production" and "powerMW" in s:
            dem[s["id"]] = s["powerMW"]
    for s in out_sites:
        if s["kind"] == "outpost":
            dem[s["id"]] = round(sum(n["powerMW"] for n in s["nodes"]), 1)
    if gen and wx is not None:
        dem["PP-1 (water extractors)"] = round(20.0 * val(wx), 1)
    dem["links (stations, trains, drones)"] = round(sum(l["powerMW"] for l in links), 1)
    total = round(sum(dem.values()), 1)
    # switched loads: a hub module's AWESOME Sink sits on a Power Switch (open it and the overflow fills instead); it must
    # fit in what is there, but it need not keep the margin
    switched = {f"{s['id']} AWESOME Sink (on a Power Switch)": 30.0 for s in out_sites
                if s.get("module") and (s["module"].get("sink", True) is not False) and "Build_ResourceSink_C" in tl["buildings"]}
    sw_total = round(sum(switched.values()), 1)
    supply = spare if grid else gens * (gd["buildings"][gen]["powerProduction"] if gen else 0)
    if grid:   # power lines: tie-in -> every other site, and along each outpost's feeder from the site it feeds
        pos_of = {s["id"]: [s["x"], s["y"], s["z"]] for s in out_sites}

        def power_line(to, frm, a, b, along=None, detour=1.0):
            Lp = dist(a, b) * detour
            spans = max(1, math.ceil(Lp / POWER_SPAN - 1e-9))
            bom = bom_of("Build_PowerPoleMk1_C", spans)
            bom_of("Build_PowerLine_C", spans, bom)
            lk = {"id": f"PL-{to}", "from": frm, "to": to, "mode": "power", "items": [], "straightM": round(dist(a, b), 1), "lengthM": round(Lp, 1),
                  "spans": spans, "poles": spans, "points": [[round(v, 1) for v in a], [round(v, 1) for v in b]], "powerMW": 0.0,
                  "bom": {k: math.ceil(v) for k, v in bom.items()}, "note": f"estimate: one Power Pole Mk.1 and one line per {POWER_SPAN:g} m"}
            if frm == "GRID":
                lk["fromAt"] = [round(v, 1) for v in a]
            if along:
                lk["along"] = along
            return lk
        feeders = {}
        for l in links:
            if sites.get(l["from"], {}).get("kind") == "outpost" and l["from"] not in feeders:
                feeders[l["from"]] = l
        plinks = []
        for s in out_sites:
            if s["kind"] not in ("outpost", "source", "station", "yard"):   # sources and existing stations have their own power; yards draw none
                plinks.append(power_line(s["id"], "GRID", tie, pos_of[s["id"]]))
        for s in out_sites:
            if s["kind"] == "outpost":
                fl_ = feeders.get(s["id"])
                host = fl_["to"] if fl_ and fl_["to"] in pos_of else None
                plinks.append(power_line(s["id"], host, pos_of[host], pos_of[s["id"]], fl_["id"], BELT_DETOUR) if host else
                              power_line(s["id"], "GRID", tie, pos_of[s["id"]]))
        down = {}   # MW each line carries: its site, plus the outposts fed through that site
        for pl in plinks:
            down[pl["to"]] = dem.get(pl["to"], 0.0)
        for pl in plinks:
            if pl["from"] != "GRID":
                down[pl["from"]] = down.get(pl["from"], 0.0) + dem.get(pl["to"], 0.0)
        for pl in plinks:
            pl["carriesMW"] = round(down.get(pl["to"], 0.0), 1)
        links += plinks
    # BOM
    bysite = {}
    for s in out_sites:
        b = {}
        if s["kind"] == "outpost":
            for n in s["nodes"]:
                bom_of(n["minerClass"], 1, b)
                bom_of(next(bt["class"] for bt in belt_tiers if bt["tier"] == n["collectorTier"]), n["collectM"] / 2.0, b)
            bom_of("Build_PowerPoleMk1_C", len(s["nodes"]), b)
        elif s["kind"] == "power":
            bom_of(gen, s["count"], b); bom_of("Build_WaterPump_C", (s.get("water") or {}).get("extractors", 0), b)
        elif s["kind"] == "yard":   # the standard yard modules: containers and their belts (platforms and stations are on the links)
            bom_of(s["containers"]["class"], s["containers"]["count"], b)
            bom_of(belt_tiers[0]["class"], 40.0 * s["modules"] / 2.0, b)
        elif s["kind"] == "production" and s["id"] in plans:
            for st in plans[s["id"]]["steps"]:
                bom_of(st["machineClass"], st["machines"], b)
            for n in s.get("nodes", []):   # the factory's own miners, their belts to the intake and poles (placed by hand)
                bom_of(n["minerClass"], 1, b)
                bom_of(next(bt["class"] for bt in belt_tiers if bt["tier"] == n["collectorTier"]), n["collectM"] / 2.0, b)
                bom_of("Build_PowerPoleMk1_C", 1, b)
            w = s.get("water")
            if w:   # water extractors, the main from the water and its pump (placed by hand)
                bom_of(w["extractorClass"], w["extractors"], b)
                if w["pipeClass"]:
                    bom_of(w["pipeClass"], w["pipes"] * w["mainM"] / 2.0, b)
                if w["pumpClass"]:
                    bom_of(w["pumpClass"], w.get("pumps", 1), b)
        bysite[s["id"]] = {k: math.ceil(v) for k, v in b.items()}
    tot_bom = {}
    for b in list(bysite.values()) + [l["bom"] for l in links]:
        for k, v in b.items():
            tot_bom[k] = tot_bom.get(k, 0) + v
    raw_eq = round(sum(v * rawcost(by_name.get(k.lower(), k)) for k, v in tot_bom.items()), 0)
    # gate G0
    fails += [i for i in issues if i.startswith("target ") or i.startswith("pinned node") or "local node" in i]
    tgt_out = []
    for t in targets:
        r = chosen if t["rate"] == "max" else float(t["rate"])
        if no_hub:   # delivered at the output docks of the factories that make it
            at_ = {s["id"]: s["delivers"][t["item"]] for s in out_sites if s["kind"] == "production" and t["item"] in s.get("delivers", {})}
            got = sum(at_.values())
            tgt_out.append({"item": t["item"], "rate": r, "deliveredAt": sorted(at_), "dock": "output", "delivered": round(got, 2)})
        else:
            h = hubio.get(t["item"], {})
            got = h.get("in", 0) - h.get("out", 0)
            tgt_out.append({"item": t["item"], "rate": r, "deliveredAt": ["HUB"], "dock": "hub", "delivered": round(got, 2)})
        if got < r - 1e-3:
            fails.append(f"target {t['item']} {r}/min not met")
    for n in used_nodes:
        if val(n["e"]) > n["cap"] + 1e-6:
            fails.append(f"node {n['id']} over its rate")
    if grid:
        req = round(total * (1 + margin), 1)
        if (over is not None and val(over) > 1e-6) or req > spare + 1e-6:
            fails.append(f"grid: demand {total} MW x {1 + margin:.2f} = {req} MW is above the grid's spare capacity {spare:g} MW (power.spareMW)")
        warnings.append(f"grid: the spare capacity {spare:g} MW at the tie-in ({tie[0]:.0f}, {tie[1]:.0f}) is an input (power.spareMW), not read from the save; check it in the game")
    elif not gen:
        fails.append("power: no supply planned (no generator unlocked or power.generator none); give power.source 'grid' with tieIn and spareMW")
    elif supply < total * (1 + margin) - 1e-6:
        fails.append(f"power {supply} MW < demand {total} MW x {1 + margin:.2f}")
    if sw_total and (grid or gen):
        cap_, tot_s = (spare if grid else supply), round(total + sw_total, 1)
        if tot_s > cap_ + 1e-6:
            fails.append(f"power: demand {total} MW + {sw_total:g} MW switched ({', '.join(switched)}) = {tot_s} MW is above the {'spare capacity' if grid else 'supply'} {cap_:g} MW")
        elif tot_s * (1 + margin) > cap_ + 1e-6:
            warnings.append(f"power: with {', '.join(switched)} on ({sw_total:g} MW) the demand is {tot_s} MW, {cap_ - tot_s:.0f} MW under the "
                            f"{'spare capacity' if grid else 'supply'} {cap_:g} MW: less than the {margin:.0%} margin. Open the switch when the grid "
                            f"runs short (the overflow bay then fills and the intake backs up; nothing breaks), or add generation")
    for s in out_sites:
        for i, e in (s.get("external") or {}).items():
            if e.get("declared") is not None and e["rate"] > float(e["declared"]) + 1e-3:
                fails.append(f"{s['id']}: external input {i} {e['rate']:g}/min is above the declared {e['declared']:g}/min")
    for l in links:
        if l["mode"] == "power":
            continue
        lim = 1.0 if l["mode"] == "belt" else 0.9
        if l.get("utilisation") and l["utilisation"] > lim + 1e-6:
            fails.append(f"{l['id']} at {l['utilisation']:.0%} of capacity")
        if (l["mode"] if l["mode"] != "rail" else "train") not in modes_ok:
            fails.append(f"{l['id']} uses {l['mode']}, not unlocked {at_basis}")
        for b_ in l.get("belts", []):
            if b_["tier"] not in {bt["tier"] for bt in belt_tiers}:
                fails.append(f"{l['id']} belt {b_['tier']} is not in the basis")
        for p_ in l.get("pipes", []):
            if p_["tier"] not in {pt["tier"] for pt in pipe_tiers}:
                fails.append(f"{l['id']} pipe {p_['tier']} is not in the basis")
    for s in out_sites:
        for n in s.get("nodes", []):
            if n["miner"] not in {m["tier"] for m in ext_tiers(by_name[n["item"].lower()])}:
                fails.append(f"{s['id']} node {n['id']}: miner {n['miner']} is not in the basis")
            if n["clock"] > 1.0 + 1e-6:
                fails.append(f"{s['id']} node {n['id']}: miner clock {n['clock']:.3f} over 100 %")
    if grid:
        pw = {"source": "grid", "tieIn": tie, "spareMW": spare, "requiredMW": round(total * (1 + margin), 1), "overloadMW": round(val(over), 1) if over is not None else 0.0,
              "demandMW": dem, "totalDemandMW": total, "supplyMW": supply, "marginPct": round(100 * (supply / total - 1), 1) if total else None,
              "switchedMW": switched, "withSwitchedMW": round(total + sw_total, 1),
              "note": power_cfg.get("note") or "spare capacity of the existing grid: an input, not read from the save"}
    else:
        pw = {"demandMW": dem, "totalDemandMW": total, "supplyMW": supply, "marginPct": round(100 * ((supply - export_mw) / total - 1), 1) if total else None,
              **({"exportMW": export_mw, "spareAfterExportMW": round(supply - export_mw - total, 1)} if export_mw else {})}
    seen_w = set()
    warnings = [w for w in warnings if w and not (w in seen_w or seen_w.add(w))]
    v2meta = {}
    if no_hub or grid or ex_info["usedNodes"] != "ignore" or local_nodes or pins:
        v2meta = {"hub": "none" if no_hub else (hub if isinstance(base.get("hub"), list) else "auto"), "power": {"source": "grid" if grid else "plant"},
                  "existing": ex_info, "localNodes": len(local_nodes), "pinnedNodes": sum(len(v) for v in pins.values())}
    res = {"meta": {"name": base.get("name", "base"), "tier": tier, "designer": tl["designer"], "belt": belt["tier"], "miner": miner["tier"],
                    "unlocks": {"basis": basis, **({"file": os.path.relpath(ufile, outdir)} if ufile else {}),
                                **({"planned": base["plannedUnlocks"]} if ufile and base.get("plannedUnlocks") else {})}, "mam": tl["mam"] if basis == "save" else mam,
                    "alternates": base.get("alternates", "none") if basis == "tier" else "save",
                    "growth": gcfg, "tiers": {**{k: [t["tier"] for t in tl[k]] for k in ("belts", "lifts", "pipes", "pumps", "miners")}, "storage": tl["storage"],
                              # every building class of the basis: tile-bp blocks a blueprint class outside it (class-locked)
                              "buildings": sorted(tl["buildings"])},
                    "modes": modes, "topology": topology, "mixedLoads": sort_ok, **v2meta,
                    "solver": {"engine": "HiGHS via scipy.optimize.milp", "status": sol.message, "powerIterations": iteration + 1, "objectiveRaw": round(float(sol.fun), 1),
                               "maxRate": None if T is None else {"item": maxt[0]["item"], "max": round(maxrate, 4), "chosen": chosen, "step": step},
                               "variables": len(M.names), "constraints": len(M.rows), "candidateNodes": len(nodes), "outposts": len(outposts)},
                    "units": "world metres (game cm / 100); world Y runs south"},
           "targets": tgt_out,
           "sites": out_sites, "links": links,
           **({"rail": rail_out} if rail_out else {}),
           "power": pw,
           "bom": {"bySite": bysite, "byLink": {l["id"]: l["bom"] for l in links}, "total": dict(sorted(tot_bom.items(), key=lambda kv: -kv[1])),
                   "rawEquivalent": raw_eq, "note": "factories: machines only (their belts, power and shell come from bom.mjs on their blueprints), plus their own "
                                                    "miners and water extractors placed by hand; vehicles not costed"},
           "gates": {"G0 master plan": {"pass": not fails, "failed": fails}}, "issues": issues, "warnings": warnings}
    json.dump(res, open(os.path.join(outdir, "masterplan.json"), "w"), indent=1)
    open(os.path.join(outdir, "masterplan.md"), "w").write(report(res))
    print(json.dumps({"gate": res["gates"], "sites": len(out_sites), "links": [(l["id"], l["from"], l["to"], l["mode"], l.get("units")) for l in links],
                      "power": res["power"]["totalDemandMW"], "supply": supply, "maxRate": res["meta"]["solver"]["maxRate"]}))

def report(r):
    m = r["meta"]
    basis = "the save" if m.get("unlocks", {}).get("basis") == "save" else "tier " + str(m["tier"])
    if m.get("unlocks", {}).get("planned"):
        basis += " plus planned research (" + ", ".join(m["unlocks"]["planned"]) + ")"
    L = [f"# Master plan: {m['name']}" + ("" if f"tier {m['tier']}" in m['name'] else f" (tier {m['tier']})"), "",
         f"Unlock basis: {basis}. "
         f"Designer {m['designer'] or 'none (hand-build)'}, belts up to {m['belt']}, miners up to {m['miner']} (tiers chosen by need, growth {m.get('growth', GROWTH_DEFAULT)}), "
         f"modes {', '.join(m['modes'])}, topology {m['topology']}. "
         f"Gate G0: {'PASS' if r['gates']['G0 master plan']['pass'] else 'FAIL ' + '; '.join(r['gates']['G0 master plan']['failed'])}.", ""]
    if m["solver"]["maxRate"]:
        mr = m["solver"]["maxRate"]
        L += [f"Highest {mr['item']} rate the nodes and modes allow: {mr['max']:.3f}/min; planned {mr['chosen']}/min.", ""]
    if m.get("hub") == "none":
        L += ["No central storage: outposts feed the plants directly and every target is delivered at the output dock of the plant that makes it.", ""]
    for t in r.get("targets", []):
        L.append(f"- Target {t['item']} {t['rate']:g}/min: {t['delivered']:g}/min delivered at {', '.join(t['deliveredAt']) or '-'} ({t['dock']} dock)")
    if r.get("targets"):
        L.append("")

    def production(s):
        out = f"{s['item']} {s['rate']:g}/min, {s.get('machines', 0)} machines, {s['powerMW']} MW" + (f", buys {', '.join(s['buy'])}" if s["buy"] else "")
        if s.get("delivers"):
            out += "; delivers " + ", ".join(f"{k} {v:g}" for k, v in s["delivers"].items()) + " at its output dock"
        if s.get("overflow"):
            out += "; overflow " + ", ".join(s["overflow"])
        for i, e in (s.get("external") or {}).items():
            out += f"; external {i} {e['rate']:g}/min at the input dock" + (f" (stock {e['stock']:g}, {e['stockHours']:g} h)" if e.get("stock") else "")
        for n in s.get("nodes", []):
            out += f"; own node {n['id']} ({n['item']}, {n['purity']}): Miner {n['miner']} at {n['clock'] * 100:.1f} %, {n['rate']:g}/min"
        w = s.get("water")
        if w:
            out += (f"; water {w['perMin']:g} m3/min: {w['extractors']} extractor(s) at {w['clock'] * 100:.1f} %, {w['mainM']:.0f} m {w['pipe']} pipe"
                    + ((f", {w['pumps']} pumps {w['pump']} in series" if w.get("pumps", 1) > 1 else f", pump {w['pump']}") if w["pump"] else ", no pump")
                    + (" (water assumed at the site)" if w["assumedAtSite"] else ""))
        for o in s.get("outlets", []):
            out += f"; by-product {o['item']} {o['perMin']:g}/min to the {o['to']}"
        return out
    L += ["## Sites", "", "| Site | Kind | Position (m) | What |", "|---|---|---|---|"]
    for s in r["sites"]:
        what = {"storage": lambda s: ", ".join(f"{k} in {v['in']:g} / out {v['out']:g}" + (f" / deliver {v['deliver']:g}" if "deliver" in v else "") for k, v in s["items"].items()),
                "outpost": lambda s: ", ".join(f"{k} {v:g}/min" for k, v in s["items"].items()) + f" from {len(s['nodes'])} node(s)",
                "production": production,
                "source": lambda s: "ships " + (", ".join(f"{k} {v:g}/min" for k, v in s["items"].items()) or "nothing") + f" from its dock ({s.get('plan') or 'planned elsewhere'})",
                "station": lambda s: ("existing" if s.get("existing") else "new") + " train station on the trunk",
                "yard": lambda s: (f"yard for {s.get('for') or s['id']}: {s['modules']} x YD-1 ({s['containers']['count']} containers, {s['slots']} stacks); receives "
                                   + (", ".join(f"{k} {v:g}/min" for k, v in s["receives"].items()) or "nothing") + f" (building materials over {s['windowMin']:g} min)"
                                   + (f"; ships {', '.join(f'{k} {v:g}/min' for k, v in s['ships'].items())}" if s.get("ships") else "")),
                "power": lambda s: (f"{s['count']} x {s.get('generatorName', s['generator'])}, {s['producedMW']} MW, {s['fuel']} {s['fuelPerMin']:g}/min"
                                + (f", {s['water']['extractors']} water extractors" if s.get("water") else "") + (f", {s['exportMW']:g} MW to the grid" if s.get("exportMW") else ""))}[s["kind"]](s)
        L.append(f"| {s['id']} | {s['kind']} | {s['x']:.0f}, {s['y']:.0f}, {s['z']:.0f} | {what} |")
    L += ["", "## Links", "", "Rail segments marked (reserved) lead to future stations: planned and kept free, built when their station is.", "",
          "| Link | From → To | Mode | Items | Length m | Units | Utilisation |", "|---|---|---|---|---|---|---|"]
    for l in r["links"]:
        u = {"belt": lambda: f"{l.get('tier', '')} belt(s)", "truck": lambda: f"{l['units']} truck(s), {l.get('trip', {}).get('roundTripMin')} min trip",
             "train": lambda: f"1 train, {l['units']} car(s), {l.get('trip', {}).get('roundTripMin')} min trip", "drone": lambda: f"{l['units']} drone(s)",
             "pipe": lambda: f"{l.get('tier', '')} pipe(s)",
             "power": lambda: f"{l['spans']} pole(s), {l.get('carriesMW', 0):g} MW" + (f", along {l['along']}" if l.get("along") else "")}.get(l["mode"], lambda: str(l.get("units", "")))()
        its = ', '.join(f"{i['item']} {i['rate']:g}" for i in l['items']) or "-"
        frm = l["from"] + (f" ({l['fromAt'][0]:.0f}, {l['fromAt'][1]:.0f})" if l.get("fromAt") else "")
        md = l["mode"] + (" (reserved)" if l.get("future") else "")
        if l["mode"] == "rail" and l.get("capacity"):
            u = f"{l['capacity']['trainsPerHour']:g} trains/h, {l['capacity']['plannedTrainsPerHour']:g} planned"
        L.append(f"| {l['id']} | {frm} → {l['to']} | {md} | {its} | {l['lengthM']:.0f} | {u} | {l.get('utilisation', 0) or 0:.0%} |")
    p = r["power"]
    if p.get("source") == "grid":
        head = (f"Power from the existing grid at the tie-in ({p['tieIn'][0]:.0f}, {p['tieIn'][1]:.0f}): demand {p['totalDemandMW']} MW, with the margin "
                f"{p['requiredMW']} MW, of {p['spareMW']:g} MW spare (an input: {p['note']}).")
    else:
        head = f"Demand {p['totalDemandMW']} MW, supply {p['supplyMW']} MW (margin {p['marginPct']}%)."
    L += ["", "## Power", "", head, "",
          "| Consumer | MW |", "|---|---|"] + [f"| {k} | {v} |" for k, v in p["demandMW"].items()]
    L += ["", "## Construction (master-plan level)", "", f"Raw-resource equivalent: {r['bom']['rawEquivalent']:.0f}. {r['bom']['note']}.", "",
          "| Item | Qty |", "|---|---|"] + [f"| {k} | {v} |" for k, v in list(r["bom"]["total"].items())[:25]]
    if r["warnings"] or r["issues"]:
        L += ["", "## Warnings", ""] + [f"- {w}" for w in r["issues"] + r["warnings"]]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    main(sys.argv)
