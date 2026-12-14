"""Measure isolated and parallel geothermal operation. Polling is read-only."""

import argparse
import json
import time
from pathlib import Path

from foreman import fetch, need

runs = Path(__file__).resolve().parents[1] / "planner/runs"


def folder(site):
    need(site in ("g5", "g6"), "Unrecognized station")
    return runs / site / "commission"


def sample(site="g5"):
    root = folder(site)
    ratings = [200, 100] if site == "g6" else [200, 200, 200]
    ids = [
        json.loads((root / (site.upper() + str(i) + ".json")).read_text())["result"][
            "actor"
        ]
        for i in range(1, len(ratings) + 1)
    ]
    game = fetch("getSessionInfo")
    need(
        game["SessionName"] == "test" and not game["IsPaused"], "Wrong world or paused"
    )
    plants = {x["ID"]: x for x in fetch("getGenerators")}
    gens = [plants[k] for k in ids]
    need(
        all(
            g["CanStart"]
            and not g["IsPaused"]
            and g["GeoMaxPower"] == minimum * 3
            and g["GeoMinPower"] == minimum
            for g, minimum in zip(gens, ratings, strict=True)
        ),
        "Generator state changed",
    )
    grid = fetch("getPower")
    # A tie can change the circuit number. Track a fixed main-grid generator.
    main = plants["Build_GeneratorFuel_C_2147149145"]["PowerInfo"]["CircuitID"]
    (m,) = [g for g in grid if main in g["AssociatedCircuits"]]
    connected = all(
        g["PowerInfo"]["CircuitID"] in m["AssociatedCircuits"] for g in gens
    )
    if not connected:
        (local,) = [
            g
            for g in grid
            if gens[0]["PowerInfo"]["CircuitID"] in g["AssociatedCircuits"]
        ]
        need(
            all(
                g["PowerInfo"]["CircuitID"] in local["AssociatedCircuits"] for g in gens
            ),
            "Incomplete local circuit",
        )
    need(not any(g["FuseTriggered"] for g in grid), "Check grid")
    return {
        "time": time.time(),
        "play": game["TotalPlayDuration"],
        "connected": connected,
        "gen": [g["ProductionCapacity"] for g in gens],
        "base": m["PowerProduction"],
        "load": m["PowerConsumed"],
        "peak": m["PowerMaxConsumed"],
        "battery": m["BatteryPercent"],
        "discharge": m["BatteryOutput"],
        "capacity": m["PowerCapacity"],
        "circuits": m["AssociatedCircuits"],
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--samples", type=int, default=1)
    p.add_argument("--site", choices=("g5", "g6"), default="g5")
    args = p.parse_args()
    root = folder(args.site)
    n = args.samples
    need(0 < n <= 300, "Use 1 to 300 readings")
    for i in range(n):
        if i:
            time.sleep(4)
        r = sample(args.site)
        with (root / "duty.jsonl").open("a") as f:
            f.write(json.dumps(r) + "\n")
        if i % 5 == 0 or i == n - 1:
            print(
                i,
                r["connected"],
                round(sum(r["gen"])),
                round(r["base"] - r["load"]),
                round(r["battery"], 1),
                flush=True,
            )
