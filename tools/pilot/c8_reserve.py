"""Read-only assessment for a finite 42% C8 campaign. Never changes clock or freight."""

import itertools
import json
import math
import subprocess
import time

import foreman as f

ROOT = f.HERE.parent / "planner/runs/c8-accelerator/commission"
# Round the expected 42% nameplate up. Independently check the live maximum
# when the next cycle starts. Reserve is relative to this additional load.
LIMIT = 480


def assess(rows, now, remaining, powder, rate, cubes, cube_rate):
    f.need(
        len(rows) > 145 and rows[-1]["at"] - rows[0]["at"] >= 625,
        "Collect at least two cycles",
    )
    f.need(0 <= now - rows[-1]["at"] < 180, "Old observations")
    f.need(
        all(0 < b["at"] - a["at"] < 10 for a, b in itertools.pairwise(rows)),
        "Power sample gap",
    )
    f.need(
        all(
            not v["trip"]
            and v["discharge"] == 0
            and v["battery"] >= 99.9
            and v["c8"]["active"]
            and abs(v["c8"]["speed"] - 40) < 0.01
            and 440 < v["c8"]["peak"] < 450
            and v["t2"]["active"]
            for v in rows
        ),
        "Check baseline loads, batteries or clock",
    )
    load = [r["c8"]["mw"] for r in rows]
    resets = sum(a > 420 and b < 180 for a, b in itertools.pairwise(load))
    f.need(resets >= 2, "Two high-to-low transitions required")
    # Test the same peak against every observed concurrent load.
    available = min(v["spare"] + v["c8"]["mw"] for v in rows)
    projected = available - LIMIT
    f.need(projected >= LIMIT * 0.25, "Concurrent load fails 25% reserve")
    f.need(
        0 < remaining <= 100
        and 39.5 <= rate <= 40.01
        and cube_rate >= 0.21
        and cubes >= 3,
        "Check C6 powder and C7 cube feed",
    )
    # A full order may be one cycle further along than elevator receipts.
    # Assume the full order and round down to 39.5/min even if C6 makes 40.
    # Allow one complete set at the inlet and a spare set at the dock.
    minutes = remaining / 0.21
    short = math.ceil(minutes * (42 - 39.5))
    f.need(powder >= short + 400, "Need two powder sets beyond projected drawdown")
    return {
        "samples": len(rows),
        "resets": resets,
        "start": rows[0]["at"],
        "end": rows[-1]["at"],
        "minimumAvailable": available,
        "minimumProjected": projected,
        "peakLimit": LIMIT,
        "remaining": remaining,
        "rate": rate,
        "cubeRate": cube_rate,
        "cubes": cubes,
        "powder": powder,
        "drawdown": short,
        "after": powder - short,
        "nominalMinutesSaved": remaining / 0.2 - minutes,
    }


def current():
    rows = list(
        map(json.loads, (ROOT / "capacity-recheck.jsonl").read_text().splitlines())
    )
    flow = json.loads(
        subprocess.check_output(
            [f.HERE.parents[1] / "scripts/factory-flow", "--json"], timeout=15
        )
    )
    f.need(not flow["paused"], "Paused")
    rates = {(r["site"], r["item"]): r for r in flow["lines"]}
    c6 = rates[("C6", "Copper Powder")]
    c7 = rates[("C7", "Pressure Conversion Cube")]
    f.need(c6["active"] == 1 and c7["active"] == 1, "Check feeding machines")
    (e,) = f.fetch("getSpaceElevator")
    (p,) = [q for q in e["CurrentPhase"] if q["Name"] == "Nuclear Pasta"]
    f.need(
        e["ID"] == "Build_SpaceElevator_C_2147315430" and p["TotalCost"] == 100,
        "Check elevator phase",
    )
    (m,) = [
        v
        for v in f.fetch("getFactory")
        if v["ID"] == "Build_HadronCollider_C_2146913520"
    ]
    f.need(
        m["Recipe"] == "Nuclear Pasta"
        and m["IsProducing"]
        and abs(m["ManuSpeed"] - 40) < 0.01,
        "Check C8",
    )
    (b,) = [
        v
        for v in f.fetch("getStorageInv")
        if v["ID"] == "Build_StorageContainerMk2_C_2147230557"
    ]
    stocks = {v["Name"]: v["Amount"] for v in m["InputInventory"]}
    powder = stocks["Copper Powder"] + sum(
        i["Amount"] for i in b["Inventory"] if i["Name"] == "Copper Powder"
    )
    return assess(
        rows,
        time.time(),
        p["RemainingCost"],
        powder,
        c6["mean"],
        stocks["Pressure Conversion Cube"],
        c7["mean"],
    )


if __name__ == "__main__":
    print(json.dumps(current(), indent=2))
