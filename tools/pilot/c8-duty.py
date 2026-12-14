"""Sample accelerator, rocket output and main-grid reserve together. Read-only."""

import argparse
import json
import time
from pathlib import Path

from foreman import fetch


def sample():
    machines = {m["ID"]: m for m in fetch("getFactory")}
    (grid,) = [v for v in fetch("getPower") if v["AssociatedCircuits"] == [3]]
    row = {
        "at": time.time(),
        "spare": grid["PowerCapacity"] - grid["PowerConsumed"],
        "battery": grid["BatteryPercent"],
        "discharge": grid["BatteryOutput"],
        "trip": grid["FuseTriggered"],
    }
    for site, target, recipe in [
        ("c8", "Build_HadronCollider_C_2146913520", "Nuclear Pasta"),
        ("t2", "Build_ManufacturerMk1_C_2147123396", "Thermal Propulsion Rocket"),
    ]:
        m = machines[target]
        if m["Recipe"] != recipe or m["PowerInfo"]["CircuitID"] != 3:
            raise ValueError("Check machine and save identity")
        row[site] = {
            "speed": m["ManuSpeed"],
            "active": m["IsProducing"],
            "mw": m["PowerInfo"]["PowerConsumed"],
            "peak": m["PowerInfo"]["MaxPowerConsumed"],
            "stock": {
                v["Name"]: v["Amount"]
                for v in m["InputInventory"] + m["OutputInventory"]
            },
        }
    return row


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seconds", type=int, default=900)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument(
        "--baseline",
        action="store_true",
        help="Collect current 40 percent operation for c8_reserve.py",
    )
    mode.add_argument(
        "--match",
        action="store_true",
        help="Record the first complete cycle at 40 percent separately",
    )
    mode.add_argument(
        "--campaign",
        action="store_true",
        help="Test the first 42 percent cycle after the reserve study",
    )
    mode.add_argument(
        "--supplement",
        action="store_true",
        help="Record the 50 percent cycle supplied via W1",
    )
    ap.add_argument(
        "--next-cycle",
        action="store_true",
        help="Start a new test at the next observed high-to-low transition",
    )
    args = ap.parse_args()
    clock, peak, interval = (42, 480, 274) if args.campaign else (40, 447, 290)
    if args.supplement:
        clock, peak, interval = 50, 600, 230
    low = 235 if args.supplement else 190
    duty = args.match or args.campaign or args.supplement
    end = time.monotonic() + args.seconds
    log = (
        Path(__file__).resolve().parents[1]
        / "planner/runs/c8-accelerator/commission/duty.jsonl"
    )
    if args.baseline:
        log = log.with_name("capacity-recheck.jsonl")
        # Refuse to combine disjoint tests after a stop or a game restart.
        log.touch(exist_ok=False)
    if duty:
        log = log.with_name(
            "supplement-duty.jsonl"
            if args.supplement
            else "campaign-duty.jsonl"
            if args.campaign
            else "match-duty.jsonl"
        )
        if log.exists():
            raise SystemExit("Inspect the existing run before starting another test")
        log.touch(exist_ok=False)
    if args.next_cycle and not duty:
        ap.error("Select a clock to test")
    wait_for_start = args.next_cycle
    prior = None
    samples = []
    while time.monotonic() < end:
        try:
            r = sample()
        except OSError:
            time.sleep(3)
            continue
        if duty:
            m = r["c8"]
            if abs(m["speed"] - clock) > 0.01 or not m["active"]:
                if samples:
                    raise SystemExit("Clock or activity changed during test")
                time.sleep(4)
                continue
            if wait_for_start:
                previous, prior = prior, r
                if not (
                    previous
                    and 0 < r["at"] - previous["at"] < 10
                    and previous["c8"]["mw"] > peak - 27
                    and m["mw"] < low
                ):
                    time.sleep(4)
                    continue
                wait_for_start = False
                print("Cycle started", r["at"], flush=True)
            if samples and m["mw"] < low and samples[-1]["c8"]["mw"] > peak - 27:
                result = {
                    "clock": clock,
                    "start": samples[0]["at"],
                    "end": r["at"],
                    "readings": len(samples),
                    "minimumSpare": min(v["spare"] for v in samples),
                    "minimumCharge": min(v["battery"] for v in samples),
                    "peak": max(v["c8"]["mw"] for v in samples),
                    "maximumDischarge": max(v["discharge"] for v in samples),
                    "maximumGap": max(
                        b["at"] - a["at"] for a, b in zip(samples, samples[1:] + [r])
                    ),
                    "trip": any(v["trip"] for v in samples),
                }
                result["pass"] = (
                    len(samples)
                    >= (54 if args.supplement else 66 if args.campaign else 70)
                    and r["at"] - result["start"] >= interval
                    and result["maximumGap"] < 10
                    and result["minimumSpare"] >= 0.25 * peak
                    and result["minimumCharge"] >= 99.9
                    and result["maximumDischarge"] == 0
                    and not result["trip"]
                    and peak - 16 < result["peak"] <= peak
                    and all(v["c8"]["peak"] <= peak + 0.01 for v in samples)
                    and (args.match or all(v["t2"]["active"] for v in samples))
                )
                with log.with_suffix(".json").open("x") as out:
                    json.dump(result, out, indent=2)
                print(result)
                break
            samples.append(r)
        with log.open("a") as s:
            print(json.dumps(r), file=s)
        time.sleep(4)
    else:
        if duty:
            raise SystemExit(
                "No complete duty cycle recorded in the observation window"
            )
