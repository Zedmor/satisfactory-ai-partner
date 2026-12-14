"""Reconcile active delivery orders and, after launch, the Tier 9 research docks."""

import json
import sqlite3
import subprocess
import time
from collections import Counter
from contextlib import closing

import foreman as f

# First signed lots predate the rotating ledger. T1 also paid for research (50)
# and the accelerator (10). No parts in an input lane are counted as delivered.
INITIAL = {
    "T2turbo": 6,
    "T1radio": 160,
    "T1cool": 320,
    "T1motor": 320,
    "T1rubber": 1920,
    "T2engine": 50,
    "T2frame": 100,
    "T2cool": 300,
    "C7frame": 20,
    "C7radio": 40,
}
SITES = {
    "T1": ("Build_ManufacturerMk1_C_2147442669", "Turbo Motor", 310),
    "T2": ("Build_ManufacturerMk1_C_2147123396", "Thermal Propulsion Rocket", 250),
    "C7": ("Build_AssemblerMk1_C_2146979627", "Pressure Conversion Cube", 100),
}
SOURCES = {
    "MotorLightweight": ("T1", "Turbo Motor"),
    "CoolingSystem": ("N3", "Cooling System"),
    "ModularFrameLightweight": ("R1", "Radio Control Unit"),
    "ModularFrameFused": ("N2", "Fused Modular Frame"),
    "Motor": ("Legacy", "Motor"),
    "Rubber": ("Legacy", "Rubber"),
    "SpaceElevatorPart_4": ("Staged", "Modular Engine"),
}


def audit_recipes(machines):
    for site, (key, recipe, order) in SITES.items():
        m = machines[key]
        (out,) = m["production"]
        f.need(
            m["Recipe"] == recipe and out["Name"] == recipe, "Check " + site + " recipe"
        )
        cycles, rem = divmod(order, out["Amount"])
        f.need(not rem, "Fractional campaign")
        cost = {i["ClassName"]: i["Amount"] * cycles for i in m["ingredients"]}
        reserved = {
            "Desc_" + lane[0] + "_C": lane[3] + INITIAL[k]
            for k, lane in f.P4_LANES.items()
            if k.startswith(site)
        }
        f.need(cost == reserved, "Check all ordered inputs at " + site)


def balances(ledger, bins):
    f.need(not ledger.get("pending"), "Reconcile unfinished Phase 4 transfer")
    f.need(set(ledger["issued"]) == set(f.P4_LANES), "Reconcile Phase 4 lanes")
    orders = Counter()
    sources = {}
    limits = {}
    lanes = {}
    for route, (item, src, dst, budget, floor, batch) in f.P4_LANES.items():
        issued = ledger["issued"][route]
        f.need(isinstance(issued, int) and 0 <= issued <= budget, "Check " + route)
        remaining = budget - issued
        if not remaining:
            continue

        def stock(actor, item=item, route=route):
            entries = bins[actor]
            f.need(
                all(v["ClassName"] == "Desc_" + item + "_C" for v in entries),
                "Mixed freight " + route,
            )
            return sum(v["Amount"] for v in entries)

        source = (
            "Build_StorageContainerMk"
            + ("1" if route == "T2engine" else "2")
            + "_C_"
            + str(src)
        )
        current = stock(source)
        if route == "T2engine":
            f.need(current == remaining, "Reconcile staged engines")
        f.need(
            item not in sources or sources[item][0] == source,
            "Multiple sources for " + item,
        )
        sources[item] = (source, current)
        orders[item] += remaining
        limits[item] = max(floor, limits.get(item, 0))
        held = stock("Build_StorageContainerMk2_C_" + str(dst))
        amount = f.lot_size(route, ledger)
        state = (
            "buffered" if held else "stock" if current < floor + amount else "eligible"
        )
        lanes[route] = {
            "issued": issued,
            "remaining": remaining,
            "held": held,
            "state": state,
            "next": amount,
        }
    materials = {}
    for item, qty in orders.items():
        n = sources[item][1]
        # At a shared source, count its stock once. Carry the highest active
        # reserve through the last release as a conservative planning margin.
        materials[item] = {
            "ordered": qty,
            "stock": n,
            "reserve": limits[item],
            "produce": max(0, qty + limits[item] - n),
        }
    return lanes, materials


def snapshot():
    # The foreman writes a pending receipt while a load is in flight.
    # Retry reads only. An unresolved receipt still needs operator review.
    with closing(
        sqlite3.connect((f.HOME / "jobs.sqlite").as_uri() + "?mode=ro", uri=True)
    ) as db:
        for attempt in range(4):
            try:
                return read_snapshot(db)
            except TransferInProgress:
                if attempt == 3:
                    raise
                time.sleep(0.5)


class TransferInProgress(ValueError):
    pass


def tier9_snapshot(api, report, data):
    f.need(f.phase5_active(api), "Check Phase 5 order")
    (tower,) = api("getSpaceElevator")
    progress = {}
    for row in tower["CurrentPhase"]:
        total, left = row["TotalCost"], row["RemainingCost"]
        f.need(type(left) is int and 0 <= left <= total, "Invalid Phase 5 balance")
        progress[row["Name"]] = f"{total - left}/{total}"
    (tech,) = [x for x in api("getSchematics") if x["ID"] == "Schematic_9-1_C"]
    data = {**data, "tier9": True, "matter": tech["Purchased"]}
    materials = {}
    if not data["matter"]:
        rates = {(v["site"], v["item"]): v["mean"] for v in report["lines"]}
        for code, (_, held, unpaid) in f.matter_stock(api).items():
            source, item = SOURCES[code.removeprefix("Desc_").removesuffix("_C")]
            materials[code] = {
                "source": source,
                "item": item,
                "stock": held,
                "ordered": unpaid,
                "produce": max(unpaid - held, 0),
                "rate": rates.get((source, item), 0),
            }
    return progress, {}, materials, data


def read_snapshot(db):
    report = json.loads(
        subprocess.check_output(
            [f.HERE.parents[1] / "scripts/factory-flow", "--json"], timeout=15
        )
    )
    f.need(not report["paused"], "Paused supply chain")

    def settings():
        return dict(
            db.execute(
                "select key,v from settings where key in ('phase4_lots','heartbeat','paused','worker','north_freight')"
            )
        )

    data = settings()
    api = f.api_cache()
    session = api("getSessionInfo")
    f.need(
        session["SessionName"] == f.SESSION and not session["IsPaused"],
        "Check active session",
    )
    ledger = json.loads(data["phase4_lots"])
    if ledger.get("pending"):
        raise TransferInProgress("Reconcile unfinished Phase 4 transfer")
    f.need(
        session["TotalPlayDuration"] >= ledger["play"],
        "Check session and save clock",
    )
    if f.phase5_active(api):
        return tier9_snapshot(api, report, data)
    machines = {m["ID"]: m for m in f.fetch("getFactory")}
    audit_recipes(machines)
    bins = {b["ID"]: b["Inventory"] for b in f.fetch("getStorageInv")}
    if settings()["phase4_lots"] != data["phase4_lots"]:
        raise TransferInProgress("Transfer in progress, sample again")
    lanes, materials = balances(ledger, bins)
    if lanes.get("T1cool", {}).get("state") == "eligible" and f.reserve_rocket_cooling(
        ledger, bins, machines
    ):
        lanes["T1cool"]["state"] = "holding for T2 cooling lot"
    if lanes.get("T1radio", {}).get("state") == "eligible" and f.reserve_cube_radios(
        ledger, bins, machines
    ):
        lanes["T1radio"]["state"] = "holding for C7 radio lot"
    (elevator,) = api("getSpaceElevator")
    f.need(elevator["ID"] == "Build_SpaceElevator_C_2147315430", "Check elevator")
    progress = {}
    for key, target in f.PHASE4_TARGETS.items():
        (p,) = [
            v for v in elevator["CurrentPhase"] if v["ClassName"] == f.NORTH[key][0]
        ]
        f.need(
            p["TotalCost"] == target and 0 <= p["RemainingCost"] <= target,
            "Check current phase",
        )
        progress[p["Name"]] = target - p["RemainingCost"]
    if settings()["phase4_lots"] != data["phase4_lots"]:
        raise TransferInProgress("Transfer in progress, sample again")
    rates = {(v["site"], v["item"]): v["mean"] for v in report["lines"]}
    for key, stock in materials.items():
        stock["source"], stock["item"] = SOURCES[key]
        stock["rate"] = rates.get(SOURCES[key], 0)
    return progress, lanes, materials, data


def main():
    progress, lanes, materials, data = snapshot()
    age = int(time.time()) - int(data["heartbeat"])
    print(" · ".join(f"{k} {v}" for k, v in progress.items()))
    print(
        "Worker",
        data["worker"],
        "heartbeat",
        age,
        "s ago",
        "CHECK" if age > 90 or data["paused"] == "1" else "",
    )
    if data.get("tier9"):
        if data["matter"]:
            print(
                "Matter Conversion purchased. Check the next Tier 9 order in the queue."
            )
            return
        print("Matter Conversion                  Unpaid    Dock  Short   Mean/min")
        for row in materials.values():
            name = row["source"] + " " + row["item"]
            print(
                f"{name:<34} {row['ordered']:>6} {row['stock']:>7} {row['produce']:>6} {row['rate']:>10.2f}"
            )
        print(
            "Dispatch stock only. Mean is gross 30-minute output before competing uses."
        )
        return
    print(
        "Source and material            Still to ship    Dock   Reserve   To make  Mean/min"
    )
    for row in materials.values():
        name = row["source"] + " " + row["item"]
        print(
            f"{name:<33} {row['ordered']:>9} {row['stock']:>7} {row['reserve']:>9} {row['produce']:>9} {row['rate']:>9.2f}"
        )
    print(
        "Empty receiving bins:",
        ", ".join(k + " " + v["state"] for k, v in lanes.items() if not v["held"])
        or "none",
    )
    print(
        "Orders exclude issued lots. Mean is gross 30-minute output before competing uses."
    )


if __name__ == "__main__":
    main()
