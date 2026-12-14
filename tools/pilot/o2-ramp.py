"""Read the isolated oil circuit, material buffers and the concrete donor line."""

import json
import sys
import time
from pathlib import Path

import actions
import foreman

dest = (
    Path(__file__).resolve().parents[1] / "planner/runs/o2/commission/design/ramp.jsonl"
)


def sample():
    f = foreman.api_cache()
    st = actions.status()
    if (
        st["session"] != "test"
        or st["paused"]
        or st["health"] != 100
        or not st["radiation_clear"]
    ):
        raise ValueError("Check Pioneer")
    (grid,) = [r for r in f("getPower") if r["AssociatedCircuits"] == [12]]
    if grid["FuseTriggered"] or grid["BatteryCapacity"] != 100:
        raise ValueError("Check B1")

    def by_id(name):
        return {int(r["ID"].rsplit("_", 1)[1]): r for r in f(name)}

    actors = {**by_id("getFactory"), **by_id("getExtractor"), **by_id("getGenerators")}
    tanks = by_id("getFluidBuffer")
    stores = by_id("getStorageInv")

    def count(rows, item):
        return sum(r["Amount"] for r in rows if r["Name"] == item)

    def output(*ids):
        return sum(actors[k]["production"][0]["CurrentProd"] for k in ids)

    group = (
        2147372114,
        2147191968,
        2147191967,
        2147191943,
        2147191942,
        2147191941,
        2146591345,
    )
    if not all(actors[k]["PowerInfo"]["CircuitID"] == 12 for k in group):
        raise ValueError("Check isolation")
    return {
        "time": time.time(),
        "play": f("getSessionInfo")["TotalPlayDuration"],
        "epoch": st["epoch"],
        "oil": output(group[0]),
        "plastic": output(*group[1:5]),
        "fuel": output(group[5]),
        "crudeTank": tanks[2147191912]["Content"],
        "fuelTank": sum(
            tanks[k]["Content"]
            for k in (2147191910, 2147191909, 2147191908, 2147191894)
        ),
        "inlet": count(actors[group[-1]]["FuelInventory"], "Fuel"),
        "mw": grid["PowerProduction"],
        "demand": grid["PowerConsumed"],
        "battery": grid["BatteryPercent"],
        "discharge": grid["BatteryOutput"],
        "shards": [actors[k]["PowerShards"] for k in (2146683513, group[-1])],
        "beams": output(2146973259, 2146253530, 2146249332),
        "north": output(2146249332),
        "concrete": count(actors[2146249332]["InputInventory"], "Concrete"),
        "limestone": output(2146683513),
        "c1": count(stores[2146501830]["Inventory"], "Concrete"),
        "stock": count(stores[2147191911]["Inventory"], "Plastic"),
        "r3": output(2146484143, 2146484142, 2146484018),
        "r2": output(2146348456, 2146348390),
    }


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    log = dest.with_name(time.strftime("ramp-%Y%m%d-%H%M%S.jsonl"))
    for i in range(n):
        for attempt in range(12):
            try:
                row = sample()
                break
            except FileExistsError:
                if attempt == 11:
                    raise
                time.sleep(0.4)
        # Preserve the original commissioning record used by o2-results.py.
        with log.open("a") as file:
            print(json.dumps(row), file=file)
        print(
            time.strftime("%T"),
            *[
                (k, round(row[k], 2))
                for k in (
                    "play",
                    "oil",
                    "plastic",
                    "fuel",
                    "fuelTank",
                    "inlet",
                    "mw",
                    "demand",
                    "battery",
                    "beams",
                    "north",
                    "stock",
                )
            ],
            flush=True,
        )
        if i + 1 < n:
            time.sleep(12)
