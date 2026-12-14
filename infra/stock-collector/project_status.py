"""Live commissioning observations for the test save and personal equipment unlocks."""

RESEARCH = {
    "Research_Mycelia_GasMask_C": "Gas Mask and Filters",
    "Research_Caterium_2_1_C": "Zipline",
    "Research_Mycelia_5_C": "Vitamin Inhaler",
    "Research_Caterium_4_3_C": "Blade Runners",
    "Schematic_6-2_C": "Jetpack",
    "Schematic_2-2_C": "Solid Biofuel",
    "Schematic_4-2_C": "Xeno-Basher",
}

# FRM actor IDs from the P0 machine tags in the test save.
OUTPUTS = [
    ("Plastic", "REF7/8", "OilRefinery", [2147216287, 2147436446]),
    ("Modular Frame", "ASM7/10", "AssemblerMk1", [2146741671, 2146833949]),
    ("Computer", "MFR4", "ManufacturerMk1", [2147401892]),
    ("Reinforced Iron Plate", "ASM17", "AssemblerMk1", [2147156540]),
    ("Rotor", "ASM18", "AssemblerMk1", [2147138771]),
    ("Cable", "CON10/13–15", "ConstructorMk1", [2147446691, 2147142554, 2147149721, 2147404380]),
    ("Concrete", "CON1–4/21", "ConstructorMk1", [2146822663, 2146823203, 2146823559, 2146823891, 2145953903]),
    ("Petroleum Coke", "REF2", "OilRefinery", [2146941905]),
]


def collect_status(fetch, session):
    schematics = {r["ID"]: r for r in fetch("/getSchematics")}
    rows = []

    def unlock(section, identifier, name):
        r = schematics.get(identifier)
        state = {True: "Unlocked", False: "To unlock"}.get(r.get("Purchased") if r else None, "Unknown")
        rows.append(dict(section=section, task=name, status=state, detail=(r or {}).get("Name", "")))

    for identifier, name in RESEARCH.items():
        unlock("kit", identifier, name)
    if session != "test":
        return rows
    machines = {r["ID"]: r for r in fetch("/getFactory")}
    for item, tags, kind, ids in OUTPUTS:
        found = [machines.get(f"Build_{kind}_C_{number}", {}) for number in ids]
        products = [p for m in found for p in m.get("production", []) if p["Name"] == item]
        rate = sum(p["CurrentProd"] for p in products)
        capacity = sum(p["MaxProd"] for p in products)
        buffers = [i for m in found for i in m.get("OutputInventory", []) if i["Name"] == item]
        full = sum(i["Amount"] >= i["MaxAmount"] > 0 for i in buffers)
        state = "Output full" if full else "Producing" if rate > 0 else "Idle"
        detail = f"{rate:.1f}/{capacity:g} per min · {full}/{len(ids)} buffers full"
        if len(products) != len(ids):
            state, detail = "Check machines", f"{len(products)}/{len(ids)} expected outputs found"
        rows.append(dict(section="p0", task=f"{item} · {tags}", status=state, detail=detail))
    generators = {r["ID"]: r for r in fetch("/getGenerators")}
    for tag, number in [(2,2147446764),(8,2147320506),(9,2147268675),(15,2147180107),
                        (16,2147401457),(17,2146889091),(19,2147448523)]:
        gen = generators.get(f"Build_GeneratorCoal_C_{number}")
        state, detail = "Unknown", "Generator missing from sample"
        measurements = {}
        if gen:
            mw = gen["RegulatedDemandProd"]
            state = "Generating" if mw > 0 else "No output"
            inventory = ", ".join(f"{i['Name']} {i['Amount']:.1f}" for i in gen["FuelInventory"])
            detail = f"{mw:.0f} MW · {inventory}"
            measurements["output_mw"] = mw
            measurements["water_m3"] = next(
                (i["Amount"] for i in gen["FuelInventory"] if i["Name"] == "Water"), None
            )
        rows.append(dict(section="p0", task=f"Generator CPG{tag}", status=state, detail=detail, **measurements))
    miners = [m for m in fetch("/getExtractor") if m["ID"] in {
        "Build_MinerMk2_C_2146883227","Build_MinerMk2_C_2146869847","Build_MinerMk2_C_2147099483"}]
    coal = [p for m in miners for p in m["production"] if p["Name"] == "Coal"]
    rows.append(dict(section="p0", task="Coal dispatch · MIN10–12",
                     status="Extraction measured" if len(coal) == 3 else "Check miners",
                     detail=f"{sum(p['CurrentProd'] for p in coal):.1f} coal/min extracted"))
    unlock("p0", "Schematic_6-7_C", "Railway Signalling")
    return rows
