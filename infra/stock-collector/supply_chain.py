"""Site and recipe rollups for the live supply chain. Never sum unrelated rates."""

from collections import Counter, defaultdict

from operations import REGISTRY, by_id, energized, generator_output

PENDING = {m["actor"]: m for m in REGISTRY["machines"] if m.get("pending")}
SITES = {m["actor"]: m["site"] for m in REGISTRY["machines"]}
FLUIDS = {
    "Nitrogen Gas",
    "Crude Oil",
    "Water",
    "Alumina Solution",
    "Fuel",
    "Heavy Oil Residue",
}
GROUPS = {
    "Extraction": "Iron Ore|Copper Ore|Caterium Ore|Limestone|Coal|Bauxite|Raw Quartz|Crude Oil|Nitrogen Gas|Water",
    "Metals": "Iron Ingot|Copper Ingot|Steel Ingot|Caterium Ingot|Quickwire|Copper Sheet",
    "Oil & fuel": "Plastic|Rubber|Petroleum Coke|Fuel|Empty Canister|Packaged Fuel",
    "Aluminum": "Alumina Solution|Aluminum Scrap|Aluminum Ingot|Aluminum Casing|Alclad Aluminum Sheet|Silica",
    "Construction": "Iron Rod|Iron Plate|Screws|Concrete|Reinforced Iron Plate|Steel Beam|Steel Pipe|Encased Industrial Beam",
    "Mechanical": "Rotor|Stator|Motor|Modular Frame|Heavy Modular Frame",
    "Wiring": "Wire|Cable|Automated Wiring",
    "Electronics": "Circuit Board|Computer|Supercomputer|AI Limiter|High-Speed Connector",
    "Radio": "Quartz Crystal|Crystal Oscillator|Radio Control Unit",
    "Advanced parts": "Fused Modular Frame|Heat Sink|Cooling System|Turbo Motor|Pressure Conversion Cube|Copper Powder",
    "Project parts": "Versatile Framework|Smart Plating|Modular Engine|Adaptive Control Unit|Electromagnetic Control Rod",
    "Space Elevator": "Assembly Director System|Magnetic Field Generator|Nuclear Pasta|Thermal Propulsion Rocket",
}
BY_ITEM = {item: k for k, items in GROUPS.items() for item in items.split("|")}


def summarize(fetch):
    power = fetch("/getPower")
    grids = energized(power)
    actors = by_id(
        fetch("/getFactory") + fetch("/getExtractor") + fetch("/getGenerators")
    )
    stock = Counter()
    radios = 0
    for b in fetch("/getStorageInv"):
        for i in b["Inventory"]:
            stock[i["Name"]] += i["Amount"]
            # Match the exact dispatch dock and automatic batch stop in radio.lua.
            if (
                b.get("ID") == "Build_StorageContainerMk2_C_2146645565"
                and i.get("ClassName") == "Desc_ModularFrameLightweight_C"
            ):
                radios += i["Amount"]
    groups = {}
    for actor, m in actors.items():
        info = m["PowerInfo"]
        generating = "RegulatedDemandProd" in m
        products = m.get("production", [])
        site = SITES.get(actor, "Legacy")
        pending = PENDING.get(actor) if products and products[0]["Name"] == "Unassigned" else None
        if generating:
            item = m["Name"].replace("-Powered Generator", " power")
            rate, cap = generator_output(m)
            running = rate > 0
            stage, unit = "Generation", "MW"
        elif products:
            item = pending["item"] if pending else products[0]["Name"]
            rate, cap = products[0]["CurrentProd"], products[0]["MaxProd"]
            stage = BY_ITEM.get(item, "Other")
            unit = "m³/min" if item in FLUIDS else "/min"
            running = m["IsProducing"]
        else:
            item = m["Name"] + " · no recipe"
            rate = cap = 0
            stage, unit, running = "Other", "/min", False
        key = (stage, site, item)
        if key not in groups:
            groups[key] = {
                "stage": stage,
                "site": site,
                "item": item,
                "unit": unit,
                "units": 0,
                "active": 0,
                "actual": 0,
                "capacity": 0,
                "inputs": defaultdict(lambda: [0, 0]),
                "blocked": Counter(),
                "missing": Counter(),
                "secondary": Counter(),
                "storage": stock[item],
                "code": products[0]["ClassName"] if products and not pending else None,
            }
        line = groups[key]
        line["units"] += 1
        line["actual"] += rate
        line["capacity"] += cap
        for product in products[1:]:
            line["secondary"][product["Name"]] += product["CurrentProd"]
        held = {i["ClassName"]: i["Amount"] for i in m.get("InputInventory", [])}
        need = []
        for ing in m.get("ingredients", []):
            q = line["inputs"][ing["Name"]]
            q[0] += ing["CurrentConsumed"]
            q[1] += ing["MaxConsumed"]
            if held.get(ing["ClassName"], 0) + 1e-4 < ing["Amount"]:
                need.append(ing["Name"])
        if generating:
            # The installed O2 fuel joint is known even at dry startup.
            # Leave measured consumption null while the inventory is empty.
            if site == "G4" and not m.get("FuelInventory"):
                line["inputs"].setdefault("Fuel", [None, None])
            for i in m.get("FuelInventory", []):
                line["inputs"].setdefault(i["Name"], [None, None])
        output = m.get("OutputInventory", products)
        full = any(
            q["MaxAmount"] > 0 and q["Amount"] >= q["MaxAmount"] - 1e-4 for q in output
        )
        circuit = info["CircuitID"]
        if info["FuseTriggered"]:
            reason = "Tripped"
        elif m["IsPaused"]:
            reason = "Standby"
        elif not actor.startswith("Build_FrackingExtractor_C_") and (circuit < 0 or grids.get(circuit, 1) <= 0):
            reason = "No power"
        elif running:
            line["active"] += 1
            continue
        elif generating:
            reason = "Reserve" if "Biomass" in item else "Idle"
        elif pending:
            reason = pending["pending"]
        elif not products:
            reason = "No recipe"
        elif site == "R1" and radios >= 200:
            reason = "Batch ready"
        elif full:
            reason = "Full"
        elif need:
            reason = "Input"
            line["missing"].update(need)
        else:
            reason = "Idle"
        line["blocked"][reason] += 1
    result = []
    for key, line in sorted(groups.items()):
        line["actual"] = round(line["actual"], 3)
        line["capacity"] = round(line["capacity"], 3)
        line["inputs"] = {
            k: [round(n, 3) if n is not None else None for n in pair]
            for k, pair in line["inputs"].items()
        }
        line["secondary"] = {k: round(n, 3) for k, n in line["secondary"].items()}
        result.append(line)
    return result
