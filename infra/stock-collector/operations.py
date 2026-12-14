"""Read-only site telemetry for the commissioned Hamburg save."""

import json
from pathlib import Path

# Match immutable actor identities, including the machine type. Never assign a
# nearby legacy line to a new project simply because the recipes are the same.
# Same order as the as-built storage tags ST-101 onward.
DOCKS = {
    "C8": [2146892724],
    "C7": [2146979626, 2146979625, 2146979558],
    "C6": [2147230558, 2147230557],
    "C5": [2147379980, 2147379979],
    "T2": [2147123310, 2147123309, 2147123308, 2147123307, 2147123306],
    "T1": [2147442583, 2147442582, 2147442581, 2147442580, 2147442579],
    "R3": [2146484017, 2146484016, 2146484015],
    "C4": [2146579248, 2146579247],
    "N2": [2146934710, 2146934606],
    "C3": [2147112480, 2147112479, 2147112478],
    "P1": [2147319595, 2147319594, 2147319493, 2147319492],
    "R1": [2146645682, 2146645681, 2146645568, 2146645567, 2146645566, 2146645565],
    "R2": [2146348389, 2146348388, 2146348320, 2146348319],
    "W1": [2146108172, 2146108171, 2146108170],
    "E1": [
        2146587529,
        2146587528,
        2146587527,
        2146587388,
        2146587387,
        2146587386,
        2146587385,
    ],
    "C1": [2146501866, 2146501865, 2146501864, 2146501830, 2146501829],
    "C2": [2146423506, 2146423505],
    "O2": [2147191911],
    "O2B": [2146310950],
    "BX": [2146664937],
}
TARGETS = {
    "C8": {"Nuclear Pasta": 0.2},
    "C7": {"Pressure Conversion Cube": 0.25},
    "C6": {"Copper Ore": 240, "Copper Ingot": 240, "Copper Powder": 40},
    "C5": {"Copper Ore": 120, "Copper Ingot": 120, "Copper Sheet": 60},
    "T2": {"Thermal Propulsion Rocket": 0.6},
    "T1": {"Turbo Motor": 0.6},
    "R3": {"Circuit Board": 20},
    "C4": {"Steel Pipe": 60},
    "G5": {"Power": 600},  # Three pure geysers at phase minimum.
    "N3": {"Heat Sink": 5.76, "Cooling System": 2.88, "Water": 14.4},
    "N2": {"Fused Modular Frame": 1},
    "C3": {"Modular Frame": 4, "Iron Plate": 12},
    "P1": {"Aluminum Casing": 60, "Alclad Aluminum Sheet": 30},
    "C1": {"Concrete": 40, "Reinforced Iron Plate": 3},
    "C2": {"Cable": 60},
    "R1": {"Radio Control Unit": 2},
    "R2": {"Computer": 3.5},
    "W1": {"Automated Wiring": 5},
    "E1": {"Assembly Director System": 0.5, "Magnetic Field Generator": 0.5},
    "O2": {"Plastic": 80, "Fuel": 80 / 3},
    "O2B": {"Plastic": 80, "Fuel": 80 / 3, "Power": 1000 / 3},
    "Propulsion": {"Modular Engine": 1},
    "N1": {"Nitrogen Gas": 120},
    "G3": {"Power": 750},
    "G4": {"Power": 250},
    "ACU": {"Adaptive Control Unit": 1},
}
REGISTRY = json.loads(Path(__file__).with_name("hamburg.json").read_text())
BAYS = REGISTRY["bays"]
SITES = {actor: ("HM-1", b["key"]) for b in BAYS for actor in b["bins"]}
SITES.update(
    {
        f"Build_StorageContainerMk{1 if site == 'BX' else 2}_C_{num}": (site, f"ST-{i}")
        for site, actors in DOCKS.items()
        for i, num in enumerate(actors, 101)
    }
)
SITES["Build_StorageContainerMk1_C_2147417352"] = ("Propulsion", "Engine staging")
for number, name in (
    (2146730507, "Plastic / rubber"),
    (2146722842, "South resin"),
    (2146725583, "Fuel resin"),
):
    SITES[f"Build_StorageContainerMk1_C_{number}"] = ("Returns", name)
for site, tag, num in (
    ("N3", "ST-101", 2145915191),
    ("N3", "ST-102", 2145915190),
    ("N3", "ST-104", 2145915064),
    ("N3", "ST-106", 2145915062),
    ("N2", "ST-105", 2146934603),
    ("HM-1", "2B01 · Overflow", 2147267458),
    ("HM-1", "2B01 · Overflow", 2147267457),
    ("HM-1", "Receiving", 2147267246),
):
    SITES["Build_StorageContainerMk2_C_" + str(num)] = (site, tag)


def by_id(rows):
    result = {r["ID"]: r for r in rows}
    if len(result) != len(rows):
        raise ValueError("duplicate FRM actor")
    return result


def inventory(rows):
    return ", ".join(
        f"{p['Name']} × {p['Amount']:,.0f}" for p in rows if p["Amount"] > 0
    )


def bay_levels(storage):
    result = []
    for b in BAYS:
        bins = [storage.get(actor) for actor in b["bins"]]
        contents = [i for r in bins if r for i in r["Inventory"] if i["Amount"] > 0]
        qty = sum(i["Amount"] for i in contents if i["ClassName"] == b["code"])
        if None in bins:
            state, qty = "Missing", None
        elif any(i["ClassName"] != b["code"] for i in contents):
            state, qty = "Mixed", None
        else:
            state = "At target" if qty >= b["target"] else "Low" if qty else "Empty"
        result.append(
            {
                "bay": b["key"],
                "item": b["item"],
                "code": b["code"],
                "goal": b["target"],
                "qty": qty,
                "state": state,
                "used": sum(r["SlotsUsed"] for r in bins) if None not in bins else None,
                "slots": sum(r["Slots"] for r in bins) if None not in bins else None,
            }
        )
    return result


def storage_rows(storage):
    for actor in sorted(storage.keys() | SITES.keys()):
        row = storage.get(actor)
        site, tag = SITES.get(actor, ("Other", "Local"))
        if row is None:
            yield {"site": site, "tag": tag, "actor": actor, "state": "Missing"}
            continue
        used, n = row["SlotsUsed"], row["Slots"]
        yield {
            "site": site,
            "tag": tag,
            "actor": actor,
            "used": used,
            "slots": n,
            "state": "Full" if used >= n > 0 else "Empty" if used == 0 else "In use",
            "contents": inventory(row["Inventory"]),
            "xyz": coords(row),
        }


def coords(r):
    return ", ".join(str(round(r["location"][k] / 100)) for k in "xyz")


def generator_output(r):
    # Geothermal production fluctuates independently of the load regulator.
    if r.get("GeoMaxPower", 0) > 0:
        return r["ProductionCapacity"], r["GeoMaxPower"]
    return r["RegulatedDemandProd"], r["ProductionCapacity"]


def measures(site, r):
    if "RegulatedDemandProd" in r:
        return "Power", *generator_output(r), False
    product = r["production"][0]
    outputs = r.get("OutputInventory", r["production"])
    full = any(i["Amount"] >= i["MaxAmount"] > 0 for i in outputs)
    return product["Name"], product["CurrentProd"], product["MaxProd"], full


def machines(actors, grids=None):
    for spec in REGISTRY["machines"]:
        site, actor = spec["site"], spec["actor"]
        r = actors.get(actor)
        row = {"site": site, "actor": actor, "item": spec["item"], "state": "Missing"}
        if r and ("RegulatedDemandProd" in r or r.get("production")):
            item, rate, capacity, full = measures(site, r)
            info = r["PowerInfo"]
            inputs = {i["ClassName"]: i["Amount"] for i in r.get("InputInventory", [])}
            need = [
                i["Name"]
                for i in r.get("ingredients", [])
                if inputs.get(i["ClassName"], 0) + 1e-4 < i["Amount"]
            ]
            running = rate > 0 if "RegulatedDemandProd" in r else r["IsProducing"]
            pending = spec.get("pending") if item == "Unassigned" else None
            if not pending and item != spec["item"]:
                row.update(state="Recipe changed", reason=item)
                yield row
                continue
            if info["FuseTriggered"]:
                state = "Tripped"
            elif r["IsPaused"]:
                state = "Standby"
            # Resource well satellite heads are driven by a separate pressurizer.
            elif not actor.startswith("Build_FrackingExtractor_C_") and (
                info["CircuitID"] < 0
                or (grids is not None and grids.get(info["CircuitID"], 1) <= 0)
            ):
                state = "Isolated"
            elif running:
                state = "Running"
            elif full:
                state = "Output full"
            elif need:
                state = "Needs input"
            else:
                state = "Idle"
            row.update(
                actual=rate,
                capacity=capacity,
                state=state,
                reason=", ".join(need) if state == "Needs input" else pending if state == "Idle" else None,
                mw=info["PowerConsumed"],
                xyz=coords(r),
                circuit=info["CircuitID"] if info["CircuitID"] >= 0 else None,
                buffer=inventory(
                    r.get(
                        "OutputInventory",
                        r.get("FuelInventory", r.get("production", [])),
                    )
                ),
            )
        yield row


def products(rows):
    for site, items in TARGETS.items():
        for item, target in items.items():
            group = [r for r in rows if (r["site"], r["item"]) == (site, item)]
            if not group:
                raise ValueError(f"No mapped output for {site} {item}")
            fault = next(
                (
                    s
                    for s in (
                        "Missing",
                        "Recipe changed",
                        "Tripped",
                        "Isolated",
                        "Standby",
                        "Needs input",
                        "Output full",
                        "Idle",
                    )
                    if any(m["state"] == s for m in group)
                ),
                None,
            )
            rate = (
                None
                if any("actual" not in m for m in group)
                else sum(m["actual"] for m in group)
            )
            reason = ", ".join(sorted({m["reason"] for m in group if m.get("reason")}))
            yield {
                "site": site,
                "item": item,
                "goal": target,
                "actual": rate,
                "state": fault or "Running",
                "reason": reason,
                "active": sum(m["state"] == "Running" for m in group),
                "units": len(group),
                "unit": "MW"
                if item == "Power"
                else "m³/min"
                if item in ("Fuel", "Nitrogen Gas", "Water")
                else "/min",
            }


def energized(power):
    """Storage can serve an otherwise isolated circuit during startup."""
    return {
        i: max(g["PowerCapacity"], g.get("BatteryOutput", 0))
        for g in power
        for i in g["AssociatedCircuits"]
    }


def observe(fetch):
    storage = by_id(fetch("/getStorageInv"))
    actors = by_id(
        fetch("/getFactory") + fetch("/getExtractor") + fetch("/getGenerators")
    )
    grids = energized(fetch("/getPower"))
    units = list(machines(actors, grids))
    train = by_id(fetch("/getTrains")).get("BP_Train_C_2147356243")
    freight = []
    if train:
        for i, car in enumerate(
            [v for v in train["Vehicles"] if v["ClassName"] == "BP_FreightWagon_C"], 1
        ):
            freight.append(
                {
                    "site": "L2",
                    "tag": f"Car {i}",
                    "state": "Derailed" if train["Derailed"] else train["Status"],
                    "contents": inventory(car["Inventory"]),
                    "station": train["TrainStation"],
                    "qty": sum(i["Amount"] for i in car["Inventory"]),
                }
            )
    for s in fetch("/getTrainStation"):
        if s["ID"].split("_")[-1] not in ("2147179698", "2147179690"):
            continue
        for dock in s["CargoInventory"]:
            freight.append(
                {
                    "site": s["Name"],
                    "tag": dock["LoadingMode"],
                    "state": dock["LoadingStatus"],
                    "contents": inventory(dock["Inventory"]),
                    "station": dock["DockingStatus"],
                    "qty": sum(i["Amount"] for i in dock["Inventory"]),
                }
            )
    elevator = [
        {
            "item": t["Name"],
            "delivered": t["Amount"],
            "goal": t["TotalCost"],
            "remaining": t["RemainingCost"],
        }
        for t in fetch("/getSpaceElevator")[0]["CurrentPhase"]
    ]
    return {
        "bays": bay_levels(storage),
        "stores": list(storage_rows(storage)),
        "units": units,
        "outputs": list(products(units)),
        "freight": freight,
        "elevator": elevator,
    }
