"""Read-only cross-check of the Hamburg campaign, including cargo on conveyors.

Usage: python phase4_reconcile.py SNAPSHOT.sav
       python phase4_reconcile.py PAID.sav --after NEW_PHASE.sav
The job database supplies signed movements up to the save, never later ones.
"""

import argparse
import json
import re
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

import foreman as f
from phase4_balance import INITIAL

TARGET = {7: 500, 6: 500, 8: 250, 9: 100}
RELEASE = re.compile(r"Released (\d+) to (\w+) · lot total (\d+)/(\d+)")


def replay(events, cutoff):
    issued = dict.fromkeys(f.P4_LANES, 0)
    for at, job, note in events:
        if at > cutoff:
            continue
        match = RELEASE.fullmatch(note)
        f.need(match is not None, "Invalid freight event")
        amount, route, count, budget = match.groups()
        f.need(route in issued, "Unexpected lane")
        expected = "p4-cubes" if route.startswith("C7") else "p4-rockets"
        limit = f.P4_LANES[route][3]
        f.need(
            job == expected
            and 0 < int(amount) <= f.P4_LANES[route][5]
            and issued[route] + int(amount) == int(count)
            and int(count) <= int(budget) == limit,
            "Missing or repeated freight receipt on " + route,
        )
        issued[route] = int(count)
    return issued


def inventory(row, fields):
    f.need(
        set(row) == set(fields.split())
        and all(type(n) is int and n >= 0 for n in row.values()),
        "Incomplete or negative inventory",
    )
    return sum(row.values())


def reconcile(save, events):
    issued = replay(events, save["at"])
    paid = {k: save["paid"][f"Desc_SpaceElevatorPart_{k}_C"] for k in TARGET}
    f.need(
        len(save["paid"]) == 4
        and all(type(n) is int and 0 <= n <= TARGET[k] for k, n in paid.items()),
        "Check elevator receipts",
    )
    fields = "output belt bin"
    stock = {
        site: inventory(
            save["outputs"][site],
            fields
            + (
                " north"
                if site in ("T2", "C8")
                else " feed inlet"
                if site in ("C6", "C7")
                else ""
            ),
        )
        for site in ("T1", "T2", "C7", "C8", "C6", "N2", "N3")
    }
    held = {k: inventory(v, "bin belt inlet") for k, v in save["lanes"].items()}
    f.need(held.keys() == issued.keys(), "Incomplete lanes")
    # Each rocket cycle produces two. Each motor placed at T2 arrived from T1.
    rockets = paid[8] + stock["T2"]
    pasta = paid[9] + stock["C8"]
    cubes = pasta + stock["C7"]
    motors = 50 + 10 + rockets + held["T2turbo"] + stock["T1"]
    f.need(
        rockets % 2 == 0
        and rockets <= 250
        and pasta <= 100
        and cubes <= 100
        and motors <= 310,
        "Incomplete cycle or production beyond reserved order",
    )
    used = {
        "T2turbo": rockets,
        "T2frame": rockets,
        "T2engine": rockets // 2 * 5,
        "T2cool": rockets * 3,
        "T1radio": motors * 2,
        "T1cool": motors * 4,
        "T1motor": motors * 4,
        "T1rubber": motors * 24,
        "C7frame": cubes,
        "C7radio": cubes * 2,
    }
    rows = {}
    for k, count in issued.items():
        supplied = INITIAL[k] + count
        f.need(
            supplied == used[k] + held[k],
            f"Reconcile {k}: supplied {supplied}, used {used[k]}, held {held[k]}",
        )
        rows[k] = {
            "supplied": supplied,
            "used": used[k],
            "held": held[k],
            "due": f.P4_LANES[k][3] - count,
        }
    return {
        "hash": save["hash"],
        "saved": save["at"],
        "play": save["play"],
        "paid": paid,
        "made": {"rockets": rockets, "pasta": pasta, "cubes": cubes, "motors": motors},
        "lanes": rows,
        "stock": stock,
        "gas": save["gas"],
        "segments": save["segments"],
    }


def census(path, *, handover=False):
    lanes = {
        k: {"receiver": v[2], "sku": "Desc_" + v[0] + "_C"}
        for k, v in f.P4_LANES.items()
    }
    args = ["node", f.HERE / "phase4-stock.mjs", path, json.dumps(lanes)]
    if handover:
        args.append("--handover")
    return json.loads(subprocess.check_output(args, timeout=120))


def audit(path):
    save = census(path)
    uri = (f.HOME / "jobs.sqlite").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        events = db.execute(
            "select at,job,note from events where note like 'Released % lot total %' order by rowid"
        )
        return reconcile(save, events)


def check_clear(save):
    """Reusable feedstock can stay. Every signed input and final product must clear."""
    f.need(set(save["lanes"]) == set(f.P4_LANES), "Missing freight lanes")
    for name, row in save["lanes"].items():
        f.need(inventory(row, "bin belt inlet") == 0, "Inspect freight at " + name)
    for site, extra in (
        ("T1", ""),
        ("T2", "north"),
        ("C7", "feed inlet"),
        ("C8", "north"),
    ):
        f.need(
            inventory(save["outputs"][site], "output belt bin " + extra) == 0,
            "Inspect unfinished delivery at " + site,
        )


def handover(before, after):
    paid = audit(before)
    proof = json.loads(
        subprocess.check_output(
            ["node", f.HERE / "phase4-paid.mjs", before, "--after", after, "--json"],
            timeout=120,
        )
    )
    new = census(after, handover=True)
    f.need(
        paid["hash"] == proof["before"] and new["hash"] == proof["after"],
        "Save changed during handover",
    )
    f.need(
        paid["paid"] == TARGET
        and all(not r["due"] and not r["held"] for r in paid["lanes"].values()),
        "Reconcile final Phase 4 issues",
    )
    check_clear(new)
    return {
        "proof": proof,
        "made": paid["made"],
        "cleared": sorted(new["lanes"]),
        "segments": new["segments"],
        "gas": new["gas"],
        "dispatch": {k: new["outputs"][k]["bin"] for k in ("N2", "N3")},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--after", type=Path)
    args = parser.parse_args()
    result = handover(args.snapshot, args.after) if args.after else audit(args.snapshot)
    print(json.dumps(result, indent=2))
