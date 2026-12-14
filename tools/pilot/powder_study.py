"""Assess the W1 supplement over two loaded C8 cycle boundaries."""

import argparse
import itertools
import json
import math
import time
from pathlib import Path

import foreman as f
import powder_supply as ps

ROOT = Path(__file__).resolve().parents[1] / "planner/runs/c8-accelerator/commission"


def sample(db, accelerator):
    def order():
        return json.loads(
            db.execute("select v from settings where key=?", (ps.KEY,)).fetchone()[0]
        )

    a = order()
    g = f.fetch("getSessionInfo")
    f.need(
        g["SessionName"] == f.SESSION
        and not g["IsPaused"]
        and a["enabled"]
        and not f.paused(db),
        "Check session, clock and freight",
    )
    row = accelerator()
    m = {v["ID"][-10:]: v for v in f.fetch("getFactory")}
    b = {
        v["ID"][-10:]: sum(i["Amount"] for i in v["Inventory"])
        for v in f.fetch("getStorageInv")
    }
    line = m["2147230559"]
    f.need(line["Recipe"] == "Copper Powder" and line["ManuSpeed"] == 100, "Check C6")
    row.update(
        play=g["TotalPlayDuration"],
        fed=a["fed"],
        staged=a["staged"],
        bay=b["2147267558"],
        ore=b["2146108172"],
        powder=b["2147230557"],
        inlet=sum(i["Amount"] for i in line["InputInventory"]),
        c6=line["IsProducing"],
        rate=line["production"][0]["CurrentProd"],
        c7=m["2146979627"]["production"][0]["CurrentProd"],
        w1=sum(m[k[-10:]]["production"][0]["CurrentProd"] for k in ps.SOURCES),
    )
    if not a.get("pending") and order() == a:
        return row


def assess(rows, remaining, now):
    first, last = rows[0], rows[-1]
    seconds = last["play"] - first["play"]
    f.need(
        0 <= now - last["at"] <= 180 and seconds >= 600 and len(rows) >= 145,
        "Need fresh ten-minute trial",
    )
    f.need(
        all(
            0 < b["at"] - a["at"] <= 10 and 0 < b["play"] - a["play"] <= 10
            for a, b in itertools.pairwise(rows)
        ),
        "Check sample gap",
    )
    f.need(
        all(
            not r["trip"]
            and not r["discharge"]
            and r["battery"] >= 99.9
            and r["t2"]["active"]
            and r["c8"]["active"]
            and abs(r["c8"]["speed"] - 42) < 0.01
            and 470 < r["c8"]["peak"] <= 480
            for r in rows
        ),
        "Check active load and battery",
    )
    f.need(
        all(
            a["fed"] <= b["fed"] and a["staged"] <= b["staged"]
            for a, b in itertools.pairwise(rows)
        )
        and all(
            0 <= r["fed"] <= r["staged"]
            and r["bay"] == 182 + r["staged"] - r["fed"]
            and r["ore"] >= 2400
            for r in rows
        ),
        "Reconcile W1 receipts",
    )
    f.need(
        last["fed"] - first["fed"] >= 300 and last["staged"] > first["staged"],
        "Check supplement",
    )
    resets = sum(
        a["c8"]["mw"] > 440 and b["c8"]["mw"] < 180 for a, b in itertools.pairwise(rows)
    )
    f.need(resets >= 2, "Observe two C8 boundaries")
    # Compare a 600 MW peak at 50% against every non-C8 load in the window.
    spare = min(r["spare"] + r["c8"]["mw"] - 600 for r in rows)
    f.need(spare >= 150, "Maintain 25 percent concurrent reserve")

    def stock(r):
        return r["powder"] + r["c8"]["stock"].get("Copper Powder", 0)

    received = stock(last) - stock(first) + 200 * resets
    # Belts can change the observed arrival rate. Also require machine evidence.
    mean = sum(r["rate"] for r in rows) / len(rows)
    f.need(
        0 < remaining <= 100
        and mean >= 49
        and last["rate"] >= 49
        and received * 60 / seconds >= 47
        and sum(r["c6"] for r in rows) >= 0.98 * len(rows)
        and last["c7"] >= 0.245
        and min(r["c8"]["stock"].get("Pressure Conversion Cube", 0) for r in rows) >= 6,
        "Check powder or cube production",
    )
    # Budget only 47/min. At 50/min consumption each remaining cycle draws 12 from reserves.
    after = stock(last) - math.ceil(remaining * 4 * (50 - 47))
    f.need(after >= 400, "Need two spare cycles")
    return {
        "seconds": seconds,
        "readings": len(rows),
        "end": last["at"],
        "resets": resets,
        "spare": spare,
        "delivered": received,
        "arrivalRate": received * 60 / seconds,
        "mean": mean,
        "remaining": remaining,
        "powder": stock(last),
        "after": after,
        "minutesSaved": remaining * (1 / 0.21 - 4),
        "peakLimit": 600,
    }


def current():
    (elevator,) = f.fetch("getSpaceElevator")
    (part,) = [
        v for v in elevator["CurrentPhase"] if v["ClassName"] == f.NORTH["p4-pasta"][0]
    ]
    f.need(
        elevator["ID"] == "Build_SpaceElevator_C_2147315430"
        and part["TotalCost"] == 100,
        "Check elevator",
    )
    rows = [
        json.loads(s) for s in (ROOT / "boost-trial.jsonl").read_text().splitlines()
    ]
    return assess(rows, part["RemainingCost"], time.time())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--collect", type=int)
    args = ap.parse_args()
    if args.collect is not None:
        import runpy

        f.need(165 <= args.collect <= 360, "Check sample count")
        accelerator = runpy.run_path(str(Path(__file__).with_name("c8-duty.py")))[
            "sample"
        ]
        db = f.open_db(f.HOME)
        with (ROOT / "boost-trial.jsonl").open("x") as out:
            for i in range(args.collect):
                if i:
                    time.sleep(3.7)
                try:
                    r = sample(db, accelerator)
                except OSError:
                    continue
                if r:
                    print(json.dumps(r), file=out, flush=True)
    print(json.dumps(current(), indent=2))
