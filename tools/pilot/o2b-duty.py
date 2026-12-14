"""Read the east polymer plant, power reserve and dispatch from live FRM."""
import json
import sys
import time
from pathlib import Path

import actions
import foreman as f

ROOT = Path(__file__).resolve().parents[1] / "planner/runs/o2b/commission"


def sample():
    def freight():
        for i in range(12):
            try:
                st = actions.status()
                f.need(st["session"] == "test" and not st["paused"], "Check play state")
                r = actions.call('warehouse', op='electronics', command='status', session='test', expected_epoch=st['epoch'])
                f.need(r.get("version") in (11, 17) and not r.get("fault"), "Check electronics")
                c = actions.call('warehouse', op='collector', command='status', session='test', expected_epoch=st['epoch'])
                f.need(c.get("version") in (16, 17, 18) and c.get("enabled") and not any(c.get(k) for k in
                    ("fault", "spillFault", "returnFault")), "Check oil collector receipts")
                oil = c.get("oilPickups") or {}
                return (r.get("eastSent", 0), r["totals"].get("Desc_Computer_C", 0),
                        oil.get("Build_StorageContainerMk2_C_2146310950", 0),
                        oil.get("Build_StorageContainerMk2_C_2147191911", 0),
                        c.get("lastOilSort"), st["epoch"])
            except FileExistsError:
                if i == 11:
                    raise
                time.sleep(.35)

    sent, computers, east_pickup, west_pickup, sorter, epoch = freight()
    api = f.api_cache()
    def index(op):
        return {int(a["ID"].split("_")[-1]): a for a in api(op)}
    machines = index("getFactory")
    stores = index("getStorageInv")
    pump = index("getExtractor")[2146346979]
    generators = index("getGenerators")
    units = [machines[k] for k in (2146311007, 2146311006, 2146310982, 2146310981, 2146310980)]
    engines = [generators[k] for k in (2146310922, 2146310917)]
    grid, = [r for r in api("getPower") if r["AssociatedCircuits"] == [3]]
    f.need(not grid["FuseTriggered"] and generators[2146591345]["PowerInfo"]["CircuitID"] == 12, "Check isolation")
    f.need(all(r["PowerInfo"]["CircuitID"] == 3 for r in [pump, *units, *engines]), "Check east feeder")

    def amount(k, item):
        return sum(r["Amount"] for r in stores[k]["Inventory"] if r["Name"] == item)

    def rate(m, product):
        r, = [p for p in m["production"] if p["Name"] == product]
        return round(r["CurrentProd"], 2)

    after, _, east_after, west_after, _, current = freight()
    if (sent, east_pickup, west_pickup, epoch) != (after, east_after, west_after, current):
        return None  # A transfer straddled the inventory observation.
    return dict(at=time.time(), shipped=sent, computers=computers, epoch=epoch,
                eastPickup=east_pickup,westPickup=west_pickup,sorter=sorter,
                central=[amount(k,"Plastic") for k in (2147267424,2147267423)],
                fuelStock=[round(sum(v["Amount"] for v in g["FuelInventory"] if v["Name"]=="Fuel"),2) for g in engines],
                outlets=[round(sum(v["Amount"] for v in u["OutputInventory"] if v["Name"]=="Plastic")) for u in units[:4]],
                generated=[round(r["RegulatedDemandProd"], 2) for r in engines],
                r2=sum(rate(machines[k], "Computer") for k in [2146348456,2146348390]),
                r3=sum(rate(machines[k], "Circuit Board") for k in [2146484143,2146484142,2146484018]), play=api("getSessionInfo")["TotalPlayDuration"],
                crude=rate(pump, "Crude Oil"), plastic=sum(rate(r, "Plastic") for r in units[:4]),
                running=[r["IsProducing"] for r in units], fuel=rate(units[-1], "Fuel"),
                generation=[round(r["DynamicProdCapacity"], 2) for r in engines],
                reserve=round(grid["PowerCapacity"] - grid["PowerConsumed"], 1),
                battery=grid["BatteryPercent"], east=amount(2146310950, "Plastic"),
                west=amount(2147191911, "Plastic"), roof=amount(2146484016, "Plastic"),
                boards=amount(2146348388, "Circuit Board"))


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    f.need(1 <= n <= 360, "Use 1–360 readings")
    for i in range(n):
        reading = sample()
        if reading is None:
            time.sleep(1)
            reading = sample()
            f.need(reading is not None, "Check dispatch cadence")
        if n > 1:
            with (ROOT / "trunk-duty.jsonl").open("a") as file:
                print(json.dumps(reading), file=file)
        if i % 6 == 0 or i == n-1:
            print({k:v for k,v in reading.items() if k not in ("epoch","sorter")}, flush=True)
        if i+1 < n:
            time.sleep(10)
