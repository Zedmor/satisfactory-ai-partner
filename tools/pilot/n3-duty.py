"""Check N3 dispatch and nitrogen while both Phase 4 production lines are active."""

import argparse
import itertools
import json
import time
from pathlib import Path

import foreman as f

ROOT = Path(__file__).resolve().parents[1] / "planner/runs/n3/commission"


def sample(db):
    def orders():
        ledger = json.loads(
            db.execute("select v from settings where key='phase4_lots'").fetchone()[0]
        )
        if ledger.get("pending"):
            return None
        return (ledger["epoch"], ledger["issued"]["T1cool"], ledger["issued"]["T2cool"])

    state = orders()
    if state is None:
        return
    game = f.fetch("getSessionInfo")
    f.need(game["SessionName"] == "test" and not game["IsPaused"], "Check session")
    (grid,) = [g for g in f.fetch("getPower") if g["AssociatedCircuits"] == [3]]
    machines = {r["ID"]: r for r in f.fetch("getFactory")}
    row = {
        "play": game["TotalPlayDuration"],
        "at": time.time(),
        "epoch": state[0],
        "motor": state[1],
        "rocket": state[2],
        "spare": grid["PowerCapacity"] - grid["PowerConsumed"],
        "battery": grid["BatteryPercent"],
        "discharge": grid["BatteryOutput"],
        "trip": grid["FuseTriggered"],
    }
    for site, key, recipe in [
        ("sinks", "Build_AssemblerMk1_C_2145915289", "Heat Sink"),
        ("cooling", "Build_Blender_C_2145915192", "Cooling System"),
        ("t1", "Build_ManufacturerMk1_C_2147442669", "Turbo Motor"),
        ("t2", "Build_ManufacturerMk1_C_2147123396", "Thermal Propulsion Rocket"),
        ("c8", "Build_HadronCollider_C_2146913520", "Nuclear Pasta"),
    ]:
        m = machines[key]
        f.need(
            m["Recipe"] == recipe and m["PowerInfo"]["CircuitID"] == 3, "Check " + site
        )
        row[site] = {
            "running": m["IsProducing"],
            "speed": m["ManuSpeed"],
            "rate": m["production"][0]["CurrentProd"],
            "mw": m["PowerInfo"]["PowerConsumed"],
            "inputs": {i["Name"]: i["Amount"] for i in m["InputInventory"]},
        }
    (gas,) = [
        m
        for m in f.fetch("getExtractor")
        if m["ID"] == "Build_FrackingExtractor_C_2147260805"
    ]
    row["gas"] = gas["production"][0]["CurrentProd"]
    row["supply"] = gas["production"][0]["MaxProd"]
    (store,) = [
        b
        for b in f.fetch("getStorageInv")
        if b["ID"] == "Build_StorageContainerMk2_C_2145915062"
    ]
    f.need(
        all(i["Name"] == "Cooling System" for i in store["Inventory"]), "Check N3 stock"
    )
    row["dock"] = sum(i["Amount"] for i in store["Inventory"])
    if orders() == state:
        return row


def stats(rows):
    start, end = rows[0], rows[-1]
    gaps = [b["play"] - a["play"] for a, b in itertools.pairwise(rows)]
    f.need(
        min(gaps) > 0 and all(r["epoch"] == start["epoch"] for r in rows),
        "Different sessions",
    )
    f.need(
        all(
            a[k] <= b[k]
            for a, b in itertools.pairwise(rows)
            for k in ("motor", "rocket")
        ),
        "Reconcile freight",
    )
    span = end["play"] - start["play"]
    freight = sum(end[k] - start[k] for k in ("motor", "rocket"))
    received = end["dock"] - start["dock"] + freight
    return {
        "seconds": span,
        "maxGap": max(gaps),
        "samples": len(rows),
        "shipped": freight,
        "received": received,
        "perMinute": received * 60 / span,
        "spare": min(r["spare"] for r in rows),
        "battery": min(r["battery"] for r in rows),
        "trip": any(r["trip"] for r in rows),
        "discharge": max(r["discharge"] for r in rows),
        "gasMin": min(r["cooling"]["inputs"].get("Nitrogen Gas", 0) for r in rows),
        "active": {
            k: sum(r[k]["running"] for r in rows)
            for k in ("sinks", "cooling", "t1", "t2", "c8")
        },
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--samples", type=int, default=40)
    ap.add_argument("--path", type=Path, default=ROOT / "balance.jsonl")
    args = ap.parse_args()
    f.need(2 <= args.samples <= 360, "Check sample count")
    db = f.open_db(f.HOME)
    results = []
    with args.path.open("x") as log:
        for i in range(args.samples):
            if i:
                time.sleep(10)
            try:
                row = sample(db)
            except (OSError, TimeoutError) as exc:
                print(type(exc).__name__, flush=True)
                continue
            if row is None:
                continue
            results.append(row)
            print(json.dumps(row), file=log, flush=True)
            if not i % 10:
                print(row["play"], row["dock"], row["cooling"], row["gas"], flush=True)
    print(stats(results))
