"""Collect the physical inventories used for construction procurement."""
import math


def collect(fetch):
    rows = []
    seen = set()

    def inventory(actor, category, pocket, items, name=None, position=None):
        identifier = actor["ID"]
        key = (identifier, pocket)
        if key in seen:
            return  # A platform can also be reported by another endpoint.
        seen.add(key)
        pos = position or actor.get("location") or actor.get("features", {}).get("geometry", {}).get("coordinates", {})
        coords = {f"{axis}_m": round(pos[axis] / 100, 1) for axis in "xyz" if axis in pos}
        for item in items:
            amount = item["Amount"]
            if not isinstance(amount, (float, int)) or not math.isfinite(amount) or amount < 0:
                raise ValueError(f"Invalid quantity for {identifier}")
            if not amount or item.get("ClassName") in ("Desc_Null", "Unassigned", ""):
                continue
            rows.append(dict(category=category, location=name or actor.get("Name") or identifier,
                             actor_id=identifier, pocket=pocket, item_class=item["ClassName"],
                             item=item["Name"], qty=amount, **coords))

    for metric, category, fields in [
        ("StorageInv", "Storage", ["Inventory"]),
        ("Player", "Backpacks", ["Inventory"]),
        ("CrateInv", "Crates", ["Inventory"]),
        ("TruckStation", "Freight", ["Inventory", "FuelInventory"]),
        ("Vehicles", "Freight", ["Inventory", "FuelInventory"]),
        ("DroneStation", "Freight", ["InputInventory", "OutputInventory", "FuelInventory"]),
        ("Drone", "Freight", ["Inventory"]),
        ("Factory", "Machine inputs", ["InputInventory", "OutputInventory"]),
        ("Generators", "Fuel / waste", ["FuelInventory", "WasteInventory"]),
        ("Doggo", "Companions", ["Inventory"]),
    ]:
        for actor in fetch("/get" + metric):
            for field in fields:
                kind = category
                if metric == "Factory" and field == "OutputInventory":
                    kind = "Machine outputs"
                if field == "FuelInventory":
                    kind = "Fuel / waste"
                name = actor.get("Name")
                if metric == "CrateInv":
                    name = actor["Type"] if actor["Type"] not in ("", "None") else "Crate"
                if metric == "Player" and not actor["Online"]:
                    name += " (offline)"
                inventory(actor, kind, field, actor[field], name=name)

    for actor in fetch("/getExtractor"):
        # production.Amount is the physical buffer; never sum CurrentProd or MaxProd.
        items = actor.get("OutputInventory")
        inventory(actor, "Machine outputs", "OutputInventory", actor["production"] if items is None else items)
    for station in fetch("/getTrainStation"):
        for platform in station["CargoInventory"]:
            inventory(platform, "Freight", "Inventory", platform["Inventory"],
                      name=f"{station['Name']} / {platform['Name']}")
    for train in fetch("/getTrains"):
        for index, car in enumerate(train["Vehicles"], 1):
            identifier = car.get("ID") or f"{train['ID']}/car-{index}"
            inventory({"ID": identifier}, "Freight", "Inventory", car["Inventory"],
                      name=f"{train['Name']} / car {index}", position=train["location"])
    inventory({"ID": "central-depot"}, "Depot", "Inventory", fetch("/getCloudInv"), name="Dimensional Depot")
    for actor in fetch("/getItemPickups"):
        inventory(actor, "Ground", "Pickup", [actor["Item"]], name="Ground pickup")
    return rows
