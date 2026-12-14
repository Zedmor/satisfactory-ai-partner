"""Collect C4 input, output, downstream inventory and circuit reserve."""

import argparse
import json
import time
import urllib.error
from pathlib import Path

import actions
import foreman as f

path = Path(__file__).resolve().parents[1] / "planner/runs/c4/commission/duty.jsonl"


def sample():
    st = actions.status()
    f.need(st["session"] == "test" and not st["paused"], "World unavailable")
    w = actions.call(
        "warehouse",
        session="test",
        expected_epoch=st["epoch"],
        op="construction",
        command="status",
    )
    f.need(
        w.get("version") in (11, 12, 13) and not any("fault" in k.lower() for k in w),
        "Check worker",
    )
    info = f.fetch("getSessionInfo")
    machines = {r["ID"].split("_")[-1]: r for r in f.fetch("getFactory")}
    bins = {r["ID"].split("_")[-1]: r["Inventory"] for r in f.fetch("getStorageInv")}

    def items(rows, key):
        return sum(x["Amount"] for x in rows if x["ClassName"] == "Desc_" + key + "_C")

    (g,) = [v for v in f.fetch("getPower") if 8 in v["AssociatedCircuits"]]
    f.need(not g["FuseTriggered"], "Check circuit")
    hall = [machines[str(2146579322 - i)] for i in range(3)]
    f.need(
        all(
            m["RecipeClassName"] == "Recipe_SteelPipe_C"
            and m["PowerInfo"]["CircuitID"] == 8
            for m in hall
        ),
        "C4 recipe or feeder",
    )
    heavy = machines["2146929165"]
    foundries = [
        machines[k] for k in ("2146732626", "2146732099", "2146731495", "2146714385")
    ]
    return dict(
        worker=w["version"],
        time=time.time(),
        epoch=st["epoch"],
        play=info["TotalPlayDuration"],
        health=st.get("health"),
        zone=st.get("in_radiation_zone"),
        rates=[m["production"][0]["CurrentProd"] for m in hall],
        running=[m["IsProducing"] for m in hall],
        inlets=[items(m["InputInventory"], "SteelIngot") for m in hall],
        ingots=items(bins["2146579248"], "SteelIngot"),
        pipe=items(bins["2146579247"], "SteelPipe"),
        legacy=items(heavy["InputInventory"], "SteelPipe"),
        hmf=heavy["production"][0]["CurrentProd"],
        upstream=[items(v["OutputInventory"], "SteelIngot") for v in foundries],
        rawMin=min(
            [
                items(v["InputInventory"], t)
                for v in foundries
                for t in ("OreIron", "Coal")
            ]
        ),
        stock=sum(
            items(bins[key], "SteelPipe") for key in ("2147267614", "2147267615")
        ),
        grid=g["PowerProduction"] - g["PowerConsumed"],
        state=w.get("checks", {}).get("c4"),
        **{k: w.get(k) for k in ("c4Intake", "c4Delivery", "c4Storage")},
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", default=1, type=int)
    n = parser.parse_args().samples
    f.need(0 < n <= 360, "1-360 samples")
    for i in range(n):
        if i:
            time.sleep(8)
        try:
            r = sample()
        except (FileExistsError, urllib.error.URLError, TimeoutError) as err:
            if i == n - 1:
                raise
            print("Skipped sample", str(err)[:100], flush=True)
            continue
        with path.open("a") as fp:
            fp.write(json.dumps(r) + "\n")
        if i % 6 == 0 or i == n - 1:
            print(
                r["state"],
                r["rates"],
                r["ingots"],
                r["pipe"],
                r["legacy"],
                round(r["hmf"], 2),
                flush=True,
            )
