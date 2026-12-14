"""Technology level: what the player can build (the unlock basis), from the tier number or from the save.
Usage: python3 -I techlevel.py <sf-game-data.json> --tier 6 [--mam all|none|"Caterium Electronics,..."] [--alternates none|all|<file.json>]
       python3 -I techlevel.py <sf-game-data.json> --unlocks <unlocks.json>        (basis 'save': save-info.mjs --unlocks)
       [--json out.json] [--guide guide.md]
--guide writes the per-tier build guide (tiers 0..9): designer, belts, pipes, miners, power, transport, storage, key products.

Library:
  unlocked(gd, tier, mam="none", alternates="none", bought=None) -> dict with
    recipes, buildings (class-name sets), designer (None|"Mk1"|"Mk2"|"Mk3"), belt / lift / pipe / pump / miner (the best
    unlocked tier), belts / lifts / pipes / pumps / miners (every unlocked tier, cheapest first: {tier, rate | headLiftM, class}),
    generators, storage, modes (belt, pipe, truck, train, drone), poles, machines, basis ('tier' | 'save').
  tier_for(table, rate, headroom=1.0) -> the cheapest entry of such a list that carries rate x headroom (pumps: head lift);
    the top entry when none does (the caller adds parallel runs).
  slab_class(u), signs_ok(u) -> the slab foundation class the basis has, and whether it has the label signs.
  load_unlocks(path) -> the save basis written by save-info.mjs --unlocks.
  from_meta(gd, meta, start_dir) -> unlocked() for a masterplan.json or layout.json meta (meta.unlocks names the basis).
This is the only place that decides what can be built: the solver, the layout, the master plan, facility.py, verify.py and
project.mjs all read it.

Basis 'tier' (default; old files behave as before): tutorial (HUB upgrades) always; milestones with tier <= T; MAM research
only when named (--mam); alternates only when named (--alternates, from hard drives); the AWESOME shop (cosmetics,
foundations, walls) is assumed bought; 'other' schematics (Starting Blueprints, follow-on unlocks such as "Petroleum Power 2")
count at their tier.
Basis 'save' (bought=...): tutorial; and the schematics bought in the save, nothing else: milestones, MAM research, hard
drives, follow-on 'other' unlocks such as "Bauxite Refinement 2", AWESOME shop items and their customizer groups (the
save lists every one it has: ResourceSink_Ladders_C, CustomizerUnlock_ColourSwatches_C; concrete foundations come with
CBG_Foundations_Concrete_C, the label signs with ResourceSink_LabelSigns_C). Tier, MAM research and alternates come from
what was bought. What the save has not bought is not planned: tile-bp writes the FICSIT foundation when the concrete one
is not unlocked, the layouts leave out the signs without the Label Sign Bundle, and tile-bp blocks (class-locked) any other
class the basis lacks.
Both: the recipes of a taken MAM schematic count even when flagged as alternates (Turbofuel, Compacted Coal); in the save
basis so do those of a bought 'other' schematic. Variable-power machines (Particle Accelerator, Converter, Quantum Encoder)
and the Geothermal Generator are included.
"""
import json, os, sys

BELTS = [("Build_ConveyorBeltMk1_C", "Mk1", 60), ("Build_ConveyorBeltMk2_C", "Mk2", 120), ("Build_ConveyorBeltMk3_C", "Mk3", 270),
         ("Build_ConveyorBeltMk4_C", "Mk4", 480), ("Build_ConveyorBeltMk5_C", "Mk5", 780), ("Build_ConveyorBeltMk6_C", "Mk6", 1200)]
LIFTS = [("Build_ConveyorLiftMk%d_C" % n, "Mk%d" % n, r) for n, (_, _, r) in zip(range(1, 7), BELTS)]
PIPES = [("Build_Pipeline_C", "Mk1", 300), ("Build_PipelineMK2_C", "Mk2", 600)]
PUMPS = [("Build_PipelinePump_C", "Mk1", 20), ("Build_PipelinePumpMk2_C", "Mk2", 50)]
MINERS = [("Build_MinerMk1_C", "Mk1", 60), ("Build_MinerMk2_C", "Mk2", 120), ("Build_MinerMk3_C", "Mk3", 240)]
DESIGNERS = [("FICSIT Blueprints", "Mk1", 32), ("FICSIT Blueprints Mk.2", "Mk2", 40), ("FICSIT Blueprints Mk.3", "Mk3", 48)]
MODES = {"truck": "Build_TruckStation_C", "train": "Build_TrainStation_C", "drone": "Build_DroneStation_C"}
STORAGE = ["Build_StorageContainerMk1_C", "Build_StorageContainerMk2_C", "Build_PipeStorageTank_C", "Build_IndustrialTank_C"]
POLES = ["Build_PowerPoleMk1_C", "Build_PowerPoleMk2_C", "Build_PowerPoleMk3_C", "Build_PowerTower_C"]
# shell pieces with a choice: the slab foundation (concrete material, else the FICSIT one of Base Building; same cost) and
# the label sign the layouts put on the cells (AWESOME shop Label Sign Bundle; left out when not bought)
SLABS = ["Build_Foundation_Concrete_8x1_C", "Build_Foundation_8x1_01_C"]
SIGN = "Build_StandaloneWidgetSign_SmallVeryWide_C"
TIER_RANK = {None: -1, "Mk1": 1, "Mk2": 2, "Mk3": 3, "Mk4": 4, "Mk5": 5, "Mk6": 6}
MACHINE_CATEGORIES = ("Manufacturer", "Smelter", "Constructor", "Assembler", "Foundry", "Refinery", "Packager", "Blender",
                      "ManufacturerVariablePower")
# building categories the planner places (with the tables above and buildings.json): an 'other' schematic that unlocks any
# of these, or a recipe made in a production building, is not a cosmetic and must be bought in the save
PLANNER_CATEGORIES = set(MACHINE_CATEGORIES) | {
    "GeneratorFuel", "GeneratorNuclear", "GeneratorGeoThermal", "ResourceExtractor", "WaterPump", "FrackingExtractor",
    "FrackingActivator", "ConveyorBelt", "ConveyorLift", "Pipeline", "PipelinePump", "PipelineJunction", "PipeReservoir",
    "AttachmentSplitter", "AttachmentMerger", "SplitterSmart", "MergerPriority", "Storage", "PowerPole", "PoleConveyor",
    "PolePipe", "DockingStation", "RailroadStation", "RailroadTrack", "TrainPlatformCargo", "TrainPlatformEmpty", "DroneStation",
    "ResourceSink", "BlueprintDesigner", "PowerStorage"}
HERE = os.path.dirname(os.path.abspath(__file__))


def opt(argv, k, d):
    return argv[argv.index(k) + 1] if k in argv else d


def schematic_list(gd):
    s = gd["schematics"]
    return list(s.values()) if isinstance(s, dict) else s


def build_class(b):
    """Game data lists unlocked buildings with or without the Build_ prefix; normalise to the building class name."""
    core = b[len("Build_"):] if b.startswith("Build_") else b
    core = core[:-2] if core.endswith("_C") else core
    return "Build_" + core + "_C"


def mam_set(S, mam):
    """MAM research display names from 'all', 'none', a comma-separated string or a list."""
    if isinstance(mam, (list, tuple, set)):
        return {m.strip() for m in mam if m and m.strip()}
    if mam == "all":
        return {x["displayName"] for x in S if x["type"] == "mam"}
    if mam in ("none", "", None):
        return set()
    return {m.strip() for m in str(mam).split(",") if m.strip()}


def planner_buildings(gd):
    """Every building class the planner can place: the tier tables, storage, poles, stations, buildings.json and the
    building categories above."""
    out = {c for t in (BELTS, LIFTS, PIPES, PUMPS, MINERS) for c, *_ in t} | set(MODES.values()) | set(STORAGE) | set(POLES)
    try:
        out |= {k for k in json.load(open(os.path.join(HERE, "buildings.json"))) if k.startswith("Build_")}
    except (OSError, ValueError):
        pass
    out |= {k for k, b in gd["buildings"].items() if b.get("category") in PLANNER_CATEGORIES or b.get("powerProduction")
            or b.get("variablePowerProduction")}
    return out


def unlocked(gd, tier, mam="none", alternates="none", bought=None):
    S = schematic_list(gd)
    R = gd["recipes"]
    if bought is not None:      # basis 'save': what the save has bought
        if isinstance(bought, dict):
            have = set(bought.get("schematics") or [])
            extra_alt = set(bought.get("alternateRecipes") or [])
        else:
            have, extra_alt = set(bought), set()
        # only what the save lists (the AWESOME shop and the customizer groups included): no cosmetic is assumed bought
        take = [x for x in S if x["type"] == "tutorial" or x["className"] in have]
        tier = max([x["tier"] for x in S if x["type"] == "milestone" and x["className"] in have] + [0])
        mam_names = {x["displayName"] for x in take if x["type"] == "mam"}
        # every recipe of a bought schematic counts (hard drives, MAM and 'other' follow-ons included)
        recipes = {r for x in take for r in x.get("unlocksRecipes", [])} | extra_alt
        basis = "save"
    else:                       # basis 'tier': everything up to the tier, MAM and alternates only when named
        mam_names = mam_set(S, mam)
        take = [x for x in S if x["type"] == "tutorial" or (x["type"] == "milestone" and x["tier"] <= tier)
                or (x["type"] == "mam" and x["displayName"] in mam_names) or x["type"] == "awesome_shop"
                or (x["type"] == "other" and x.get("tier", 0) <= max(tier, 0) and x["displayName"] != "Save Compatibility")]
        recipes = {r for x in take for r in x.get("unlocksRecipes", [])}
        alt = set()
        if alternates == "all":
            alt = {k for k, r in R.items() if r.get("isAlternate")}
        elif alternates not in ("none", "", None):
            alt = set(json.load(open(alternates)))
        # a MAM research that unlocks an 'alternate' recipe (Turbofuel, Compacted Coal) unlocks it for real
        mam_alt = {r for x in take if x["type"] == "mam" for r in x.get("unlocksRecipes", []) if R.get(r, {}).get("isAlternate")}
        # Alternates need their machine unlocked too; keep only those whose machine is available.
        recipes = {k for k in recipes if not R.get(k, {}).get("isAlternate")} | mam_alt | alt
        basis = "tier"
    buildings = {build_class(b) for x in take for b in x.get("unlocksBuildings", [])}
    names = {x["displayName"] for x in take}

    def have_all(table):
        return [t for t in table if t[0] in buildings]

    def best(table):
        got = have_all(table)
        return got[-1] if got else None

    belt, pipe, pump, miner = best(BELTS), best(PIPES), best(PUMPS), best(MINERS)
    lift = have_all(LIFTS)
    designer = None
    for nm, mk, size in DESIGNERS:
        if nm in names:
            designer = (mk, size)
    gens = sorted(k for k, b in gd["buildings"].items() if (b.get("powerProduction") or b.get("variablePowerProduction")) and k in buildings)
    machines = sorted(k for k in buildings if k in gd["buildings"] and gd["buildings"][k].get("category") in MACHINE_CATEGORIES)
    rows = lambda table, key="rate": [{"tier": t, key: r, "class": c} for c, t, r in have_all(table)]
    return {
        "basis": basis, "tier": tier, "mam": sorted(mam_names), "recipes": recipes, "buildings": buildings,
        "designer": designer[0] if designer else None, "designerM": designer[1] if designer else None,
        "belt": {"tier": belt[1], "rate": belt[2], "class": belt[0]} if belt else None,
        "lift": lift[-1][1] if lift else None,
        "pipe": {"tier": pipe[1], "rate": pipe[2], "class": pipe[0]} if pipe else None,
        "pump": {"tier": pump[1], "headLiftM": pump[2], "class": pump[0]} if pump else None,
        "miner": {"tier": miner[1], "rate": miner[2], "class": miner[0]} if miner else None,
        "belts": rows(BELTS), "lifts": rows(LIFTS), "pipes": rows(PIPES), "pumps": rows(PUMPS, "headLiftM"), "miners": rows(MINERS),
        "generators": gens, "storage": [k for k in STORAGE if k in buildings], "poles": [k for k in POLES if k in buildings],
        "modes": {"belt": belt is not None, "pipe": pipe is not None, **{m: c in buildings for m, c in MODES.items()}},
        "machines": machines,
    }


def slab_class(u):
    """The slab foundation class of an unlock basis: concrete when unlocked, else the FICSIT foundation; None when neither."""
    return next((c for c in SLABS if c in u["buildings"]), None)


def signs_ok(u):
    """Label signs (cell tags on the slab) only when the basis has the Label Sign Bundle."""
    return SIGN in u["buildings"]


def tier_for(table, rate, headroom=1.0):
    """The cheapest unlocked tier (a list from unlocked(): belts, lifts, pipes, pumps, miners) that carries rate x headroom;
    pumps compare head lift in metres. The top tier when none does (the caller decides on parallel runs)."""
    if not table:
        return None
    key = "headLiftM" if "headLiftM" in table[0] else "rate"
    need = float(rate) * float(headroom)
    for t in table:
        if t[key] >= need - 1e-6:
            return t
    return table[-1]


def load_unlocks(path):
    u = json.load(open(path))
    if u.get("basis") != "save" or "schematics" not in u:
        raise ValueError(f"{os.path.basename(path)} is not an unlock basis from save-info.mjs --unlocks")
    return u


def find_unlocks(ref, start_dir):
    """meta.unlocks.file is relative to the run directory; a layout.json sits up to three levels below it."""
    d = os.path.abspath(start_dir)
    for _ in range(5):
        p = os.path.join(d, ref)
        if os.path.exists(p):
            return p
        d = os.path.dirname(d)
    return None


def from_meta(gd, meta, start_dir, tier=None, mam=None, alternates="none"):
    """unlocked() for a masterplan.json meta (or a layout's meta.facility): meta.unlocks = {basis, file}."""
    meta = meta or {}
    u = meta.get("unlocks") or {}
    t = int(meta.get("tier", 9) if tier is None else tier)
    if u.get("basis") == "save":
        p = find_unlocks(u.get("file") or "unlocks.json", start_dir)
        if not p:
            raise FileNotFoundError(f"unlock basis {u.get('file') or 'unlocks.json'} not found above {os.path.basename(start_dir)}")
        return unlocked(gd, t, bought=load_unlocks(p))
    return unlocked(gd, t, meta.get("mam", "none") if mam is None else mam, meta.get("alternates", alternates) or "none")


def summary(gd, u):
    nm = lambda k: gd["buildings"].get(k, {}).get("displayName", k)
    return {"tier": u["tier"], "designer": u["designer"], "designerM": u["designerM"], "belt": u["belt"], "lift": u["lift"], "pipe": u["pipe"],
            "pump": u["pump"], "miner": u["miner"], "generators": [nm(g) for g in u["generators"]], "storage": [nm(s) for s in u["storage"]],
            "poles": [nm(p) for p in u["poles"]], "modes": u["modes"], "machines": [nm(m) for m in u["machines"]],
            "recipes": len(u["recipes"]), "mam": u["mam"], "basis": u["basis"],
            "tiers": {k: [t["tier"] for t in u[k]] for k in ("belts", "lifts", "pipes", "pumps", "miners")}}


def guide(gd, mam="none"):
    rows = []
    prev = set()
    for t in range(0, 10):
        u = unlocked(gd, t, mam)
        avail = {r for r in u["recipes"] if r in gd["recipes"] and gd["recipes"][r].get("products") and not gd["recipes"][r].get("isAlternate")
                 and any(c in u["machines"] for c in gd["recipes"][r].get("producedInClasses", []))}
        new = sorted({gd["recipes"][r]["products"][0]["displayName"] for r in avail - prev})
        prev = avail
        s = summary(gd, u)
        bp = {None: "none: hand-build from the DXF plans", "Mk1": "Mk1 32 m tiles", "Mk2": "Mk2 40 m tiles", "Mk3": "Mk3 48 m tiles"}[u["designer"]]
        modes = ", ".join(m for m, ok in u["modes"].items() if ok)
        gens = ", ".join(s["generators"]) or "none"
        rows.append(f"| {t} | {bp} | {u['belt']['tier'] if u['belt'] else '-'} ({u['belt']['rate'] if u['belt'] else 0}/min) | "
                    f"{u['pipe']['tier'] if u['pipe'] else '-'} | {u['miner']['tier'] if u['miner'] else '-'} | {gens} | {modes} | "
                    f"{', '.join(s['storage']) or '-'} | {', '.join(new[:14])}{' …' if len(new) > 14 else ''} |")
    head = ("| Tier | Blueprints | Belt | Pipe | Miner | Power | Transport | Storage | New products (standard recipes) |\n"
            "|---|---|---|---|---|---|---|---|---|\n")
    return head + "\n".join(rows) + "\n"


def main(argv):
    gd = json.load(open(argv[1]))["gameData"]
    mam = opt(argv, "--mam", "none")
    if "--guide" in argv:
        open(opt(argv, "--guide", "tier-guide.md"), "w").write(guide(gd, mam))
    if "--unlocks" in argv:
        b = load_unlocks(opt(argv, "--unlocks", ""))
        u = unlocked(gd, int(b.get("tier", 9)), bought=b)
    else:
        u = unlocked(gd, int(opt(argv, "--tier", "9")), mam, opt(argv, "--alternates", "none"))
    s = summary(gd, u)
    if "--json" in argv:
        json.dump(s, open(opt(argv, "--json", ""), "w"), indent=1)
    print(json.dumps(s, indent=1))


if __name__ == "__main__":
    main(sys.argv)
