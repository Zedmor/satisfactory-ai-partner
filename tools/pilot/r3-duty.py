"""Read the roof line and downstream buffers in the active Hamburg world."""

import argparse
import json
import time
import urllib.error
from pathlib import Path

import actions
import foreman as f

path = Path(__file__).resolve().parents[1] / "planner/runs/r3/commission/duty.jsonl"


def sample():
    st = actions.status()
    f.need(
        st["session"] == "test"
        and not st["paused"]
        and st["radiation_clear"]
        and st["health"] == 100,
        "Check Pioneer",
    )
    w = actions.call(
        "warehouse",
        session="test",
        expected_epoch=st["epoch"],
        op="electronics",
        command="status",
    )
    f.need(w["version"] == 9 and not w.get("fault"), "Check R3 worker")
    info = f.fetch("getSessionInfo")
    m = {v["ID"].split("_")[-1]: v for v in f.fetch("getFactory")}
    b = {v["ID"].split("_")[-1]: v["Inventory"] for v in f.fetch("getStorageInv")}
    (g,) = [v for v in f.fetch("getPower") if 3 in v["AssociatedCircuits"]]

    def amount(rows, name):
        return sum(i["Amount"] for i in rows if i["Name"] == name)

    def unit(key, product):
        v = m[str(key)]
        f.need(
            v["production"][0]["Name"] == product
            and v["PowerInfo"]["CircuitID"] == 3
            and not g["FuseTriggered"],
            "Check circuit or recipe",
        )
        return {
            "rate": v["production"][0]["CurrentProd"],
            "working": v["IsProducing"],
            "inlet": {i["Name"]: i["Amount"] for i in v["InputInventory"]},
        }

    board = "Circuit Board"
    return {
        "time": time.time(),
        "epoch": st["epoch"],
        "play": info["TotalPlayDuration"],
        "assemblers": [unit(k, board) for k in (2146484143, 2146484142, 2146484018)],
        "computers": [unit(k, "Computer") for k in (2146348456, 2146348390)],
        "sc": m["2147447445"]["production"][0]["CurrentProd"],
        "acu": m["2147395437"]["production"][0]["CurrentProd"],
        "reserve": g["PowerProduction"] - g["PowerConsumed"],
        "peak": g["PowerCapacity"] - g["PowerMaxConsumed"],
        "sheet": amount(b["2146484017"], "Copper Sheet"),
        "plastic": amount(b["2146484016"], "Plastic"),
        "boards": amount(b["2146484015"], board),
        "intake": amount(b["2146348388"], board),
        "store": amount(b["2146806084"], board),
        "o2": amount(b["2147191911"], "Plastic"),
        "worker": {
            k: w.get(k)
            for k in (
                "version",
                "status",
                "checks",
                "r3Boards",
                "r3Returns",
                "r3Sheet",
                "r3Plastic",
                "dispatch",
                "scReceipt",
                "boardReceipt",
            )
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=1)
    n = parser.parse_args().samples
    f.need(1 <= n <= 240, "1–240 samples")
    for i in range(n):
        if i:
            time.sleep(9)
        try:
            r = sample()
        except (FileExistsError, urllib.error.URLError, TimeoutError) as err:
            if i == n - 1:
                raise
            print("Skipped", err)
            continue
        with path.open("a") as fp:
            fp.write(json.dumps(r) + "\n")
        if i % 5 == 0 or i == n - 1:
            print(
                r["play"],
                [round(m["rate"], 2) for m in r["assemblers"]],
                r["boards"],
                r["intake"],
                r["worker"]["checks"],
                flush=True,
            )
