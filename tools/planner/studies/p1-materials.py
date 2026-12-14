"""P1 (aluminium works, block 1) and P0 materials for the "test" save: build cost of each stage of docs/15 from the game data,
a stock check against a save report (save-info.mjs --md), and the block's power at its clocks. Quantities (machines, metres of
belt and pipe, poles) are the docs/15 estimates; belts per 2 m and pipes per 4 m as bom.mjs.
Usage: python3 -I tools/planner/studies/p1-materials.py <sf-game-data.json> <save-report.md>"""
import json, os, re, sys, math
g = json.load(open(sys.argv[1]))["gameData"]; B = g["buildings"]; I = g["items"]
nm = lambda c: (I.get(c) or B.get(c) or {}).get("displayName", c)
# stock from the save report (storage, machine buffers)
stock = {}
sec = open(sys.argv[2]).read().split("## Inventory")[1].split("### ")[0]
for m in re.finditer(r"^\| ([^|]+) \| ([\d,]+) \| \d+ \| ([\d,.]+) \|", sec, re.M):
    stock[m.group(1).strip()] = (int(m.group(2).replace(",", "")), float(m.group(3).replace(",", "")))
def cost(cls, n):
    return {nm(c["itemClassName"]): c["amount"] * n for c in B[cls]["buildCost"]}
def add(t, d):
    for k, v in d.items(): t[k] = t.get(k, 0) + v
belt = lambda tier, m: cost(f"Build_ConveyorBelt{tier}_C", m / 2)
pipe = lambda m: cost("Build_Pipeline_C", round(m / 4))
STAGES = {
 "P0 fix v0": [("Build_WaterPump_C", 5), (pipe, 300), ("Build_StorageContainerMk1_C", 8), (belt, ("Mk3", 80))],
 "P0 unlock Railway Signalling": [("unlock", {"Computer": 50, "Steel Pipe": 400, "Copper Sheet": 1000})],
 "P1.1 site, water, alumina": [("Build_Foundation_Concrete_8x1_C", 75), ("Build_MinerMk2_C", 1), ("Build_WaterPump_C", 1), ("Build_PipelinePump_C", 1),
     ("Build_OilRefinery_C", 2), (pipe, 160), (belt, ("Mk3", 120)), ("Build_PowerPoleMk2_C", 10), ("Build_PowerLine_C", 30)],
 "P1.2 coal and quartz feeders": [("Build_MinerMk2_C", 2), (belt, ("Mk3", 620)), (belt, ("Mk3", 1250)), ("Build_ConveyorPole_C", 80),
     ("Build_PowerPoleMk1_C", 20), ("Build_PowerLine_C", 60)],
 "P1.3 ingots, finishing, docks": [("Build_ConstructorMk1_C", 4), ("Build_FoundryMk1_C", 2), ("Build_AssemblerMk1_C", 1),
     ("Build_ConveyorAttachmentSplitter_C", 4), ("Build_ConveyorAttachmentMerger_C", 6), (belt, ("Mk3", 160)), ("Build_ConveyorLiftMk3_C", 20),
     ("Build_StorageContainerMk1_C", 1), ("Build_StorageContainerMk2_C", 3), ("Build_PowerPoleMk2_C", 6), ("Build_PowerLine_C", 30)],
 "P1.4 shell for the ingot and finishing tiles (optional)": [("Build_Wall_Concrete_8x4_C", 90), ("Build_Foundation_Concrete_8x1_C", 50)],
}
PORTABLE = {"Iron Plate": 2, "Iron Rod": 4}
tot = {}
for st, parts in STAGES.items():
    t = {}
    for p, n in parts:
        if p == "unlock": add(t, n)
        elif callable(p): add(t, p(*n) if isinstance(n, tuple) else p(n))
        else:
            d = cost(p, n)
            if "Portable Miner" in d:
                pm = d.pop("Portable Miner"); add(t, {k: v * pm for k, v in PORTABLE.items()})
            add(t, d)
    t = {k: math.ceil(v) for k, v in sorted(t.items(), key=lambda kv: -kv[1])}
    add(tot, t)
    print(f"{st}: " + ", ".join(f"{v:,} {k}" for k, v in t.items()))
print()
print("| Item | P0 + P1 need | In storage | In machine buffers | Short |")
for k, v in sorted(tot.items(), key=lambda kv: -kv[1]):
    s, b = stock.get(k, (0, 0))
    short = max(0, v - s - b)
    print(f"| {k} | {v:,} | {s:,} | {int(b):,} | {short:,} |" + ("  <-- from buffers" if v > s and not short else ""))
# power (MW) at clocks
P = lambda cls, clock=1.0, n=1: n * float(B[cls]["powerConsumption"]) * clock ** 1.321928
mw = {"Miner Mk.2 bauxite": P("Build_MinerMk2_C"), "Miner Mk.2 coal": P("Build_MinerMk2_C"), "Miner Mk.2 quartz 25 %": P("Build_MinerMk2_C", 0.25),
      "Water extractor": P("Build_WaterPump_C"), "Pump": P("Build_PipelinePump_C"), "Refinery alumina": P("Build_OilRefinery_C"), "Refinery scrap 50 %": P("Build_OilRefinery_C", 0.5),
      "Constructor silica x3 88.9 %": P("Build_ConstructorMk1_C", 100 / 112.5, 3), "Foundry x2": P("Build_FoundryMk1_C", 1, 2), "Assembler alclad": P("Build_AssemblerMk1_C"), "Constructor casing": P("Build_ConstructorMk1_C")}
print("power MW", round(sum(mw.values()), 1), {k: round(v, 1) for k, v in mw.items()})
