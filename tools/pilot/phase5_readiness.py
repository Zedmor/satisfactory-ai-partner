"""Size the next campaign against the local game data and supply-chain snapshot.

Run with the planner venv. Reads private flow.json, stock.json and unlocks.json
from a working directory. Writes solver evidence and public numeric schedules there.
No game or network writes.
"""

import argparse
import collections
import csv
import json
import subprocess
import sys
from pathlib import Path

PLANNER = Path(__file__).resolve().parents[1] / "planner"
DATA = (
    PLANNER.parents[1]
    / "references/ficsit-foreman/packages/sf-game-data/data/stable/sf-game-data.json"
)

# Reserve two ends of one freight connection. Only build what the survey needs.
YARD = {"TrainStation": 1, "TrainDockingStation": 2, "StorageContainerMk2": 4}
BLOCKS = {
    "Two rail yards": {k: n * 2 for k, n in YARD.items()},
    "SAM and fluctuators": {"MinerMk3": 1, "ConstructorMk1": 2, "ManufacturerMk1": 1},
    "Powder extension": {"MinerMk3": 2, "SmelterMk1": 16, "ConstructorMk1": 2},
    "Matter and final assembly": {
        "HadronCollider": 3,
        "Converter": 4,
        "QuantumEncoder": 3,
        "Blender": 1,
        "ConstructorMk1": 1,
        "ManufacturerMk1": 2,
    },
}
UNLOCKS = ["Schematic_9-1_C", "Schematic_9-2_C", "Schematic_9-4_C"]


def read(path):
    return json.loads(path.read_text())


def costs(game, rows, count=1):
    result = collections.Counter()
    for row in rows:
        result[game["items"][row["itemClassName"]]["displayName"]] += (
            row["amount"] * count
        )
    return result


def lots(game):
    result = {}
    for key in UNLOCKS:
        s = game["schematics"][key]
        result[s["displayName"]] = costs(game, s["cost"])
    for label, machines in BLOCKS.items():
        result[label] = collections.Counter()
        for machine, count in machines.items():
            recipe = game["buildings"][f"Build_{machine}_C"]["buildCost"]
            if not recipe:
                raise ValueError(f"Missing construction costs for {machine}")
            result[label].update(costs(game, recipe, count))
    return result


def solve(directory, data, name, orders, minutes):
    output = directory / (name + ".json")
    gates = directory / ("gates-" + name + ".json")
    mam = ",".join(read(directory / "unlocks.json")["mam"]) or "none"
    others = ",".join(
        f"{k}={v / minutes}" for k, v in orders.items() if k != "Nuclear Pasta"
    )
    with (directory / (name + ".log")).open("w") as log:
        for cmd in [
            [
                "solve.py",
                data,
                "Nuclear Pasta",
                str(orders["Nuclear Pasta"] / minutes),
                output,
                "--also",
                others,
                "--tier",
                "9",
                "--mam",
                mam,
                "--alternates",
                "none",
                "--open-raw",
            ],
            ["verify.py", "--plan", output, gates],
        ]:
            subprocess.run(
                [sys.executable, "-I", *cmd], cwd=PLANNER, stdout=log, check=True
            )
    if not read(gates)["G1 plan"]["pass"]:
        raise ValueError(f"{name} failed the mass balance check")
    plan = read(output)
    if {s["item"]: s["perMin"] for s in plan["products"]} != {
        k: round(v / minutes, 3) for k, v in orders.items()
    }:
        raise ValueError(f"Check {name} deliveries against the game orders")
    print(name, plan["totals"], flush=True)
    return plan


def rates(plan):
    result = {}
    for kind, key in (("steps", "ratePerMin"), ("raw", "perMin")):
        for s in plan[kind]:
            code = s["itemClass"]
            if code in result:
                raise ValueError("Split recipes require explicit aggregation")
            result[code] = (s, s[key])
    return result


def schedules(directory, data):
    game = read(data)["gameData"]
    (phase,) = [p for p in game["projectAssemblyPhases"] if p["phase"] == 5]
    orders = costs(game, phase["cost"])
    groups = lots(game)
    capital = sum(groups.values(), collections.Counter())
    stock = {b["Material"]: b for b in read(directory / "stock.json")["bays"]}
    flow = read(directory / "flow.json")
    if flow["paused"]:
        raise ValueError("Select an operating snapshot")
    with (directory / "procurement.csv").open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(
            [
                "Material",
                *groups,
                "Total",
                "HM-1",
                "Other recorded stock",
                "Gap vs HM-1 only",
            ]
        )
        for k, v in sorted(capital.items()):
            b = stock.get(k, {})
            n = b.get("In bay") or 0
            writer.writerow(
                [
                    k,
                    *(c[k] for c in groups.values()),
                    v,
                    n,
                    b.get("Outside") or 0,
                    max(v - n, 0),
                ]
            )
    # Portable miners are built at the equipment workshop on this save.
    demand = orders + capital
    demand.pop("Portable Miner")
    cases = [(str(m), orders, m) for m in (4000, 2000, 1000)] + [
        ("provisioned", demand, 2000)
    ]
    slow, base, fast, loaded = [rates(solve(directory, data, *case)) for case in cases]
    with (directory / "capacity.csv").open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(
            [
                "Item",
                "Recipe or source",
                "Unit",
                "4000 min",
                "2000 min",
                "1000 min",
                "2000 min with procurement",
                "Installed gross",
                "Mean gross 30 min",
                "Minimum gap with procurement",
                "Base machines",
                "Base peak MW",
            ]
        )
        for code, (s, need) in sorted(
            loaded.items(), key=lambda pair: pair[1][0]["item"]
        ):
            lines = [l for l in flow["lines"] if l["code"] == code]
            installed = sum(l["capacity"] for l in lines)
            mean = (
                sum(l["mean"] for l in lines)
                if all(l["mean"] is not None for l in lines)
                else None
            )
            ref = base.get(code, ({}, 0))[0]
            writer.writerow(
                [
                    s["item"],
                    s.get("recipe", "Extraction"),
                    "m3/min" if s.get("fluid") or s.get("outPipe") else "items/min",
                    *(case.get(code, ({}, 0))[1] for case in (slow, base, fast)),
                    need,
                    round(installed, 3),
                    round(mean, 3) if mean is not None else "",
                    round(max(0, need - installed), 3),
                    ref.get("machines", ""),
                    ref.get("powerMaxMW", ""),
                ]
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--data", type=Path, default=DATA)
    args = parser.parse_args()
    schedules(args.directory.resolve(), args.data.resolve())
