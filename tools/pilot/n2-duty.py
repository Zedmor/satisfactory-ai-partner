"""Record the N2 dispatch bin and blender over active play time."""

import argparse
import json
import time
from pathlib import Path

import actions
import foreman as f

folder = Path(__file__).resolve().parents[1] / "planner/runs/n2/commission"


def sample():
    api = f.api_cache()
    game = api("getSessionInfo")
    f.need(
        game["SessionName"] == "test" and not game["IsPaused"], "Check active session"
    )
    st = actions.status()
    f.need(st["session"] == "test" and not st["paused"], "Check live world")
    w = actions.call(
        "warehouse",
        op="construction",
        command="status",
        session="test",
        expected_epoch=st["epoch"],
    )
    f.need(
        w["version"] >= 10 and not w.get("fault") and not w.get("n2Fault"),
        "Check N2 deliveries",
    )
    (p,) = [m for m in api("getFactory") if m["ID"] == "Build_Blender_C_2146934711"]
    f.need(p["RecipeClassName"] == "Recipe_FusedModularFrame_C", "Wrong recipe")
    bins = {b["ID"]: b["Inventory"] for b in api("getStorageInv")}
    out = bins["Build_StorageContainerMk2_C_2146934603"]
    f.need(
        all(i["ClassName"] == "Desc_ModularFrameFused_C" for i in out), "Mixed output"
    )
    (grid,) = [g for g in api("getPower") if 3 in g["AssociatedCircuits"]]
    return {
        "time": time.time(),
        "epoch": st["epoch"],
        "play": game["TotalPlayDuration"],
        "inputs": {i["Name"]: i["Amount"] for i in p["InputInventory"]},
        "rate": p["production"][0]["CurrentProd"],
        "producing": p["IsProducing"],
        "dispatch": sum(i["Amount"] for i in out),
        "freight": w.get("n2Delivery"),
        "checks": w.get("checks", {}).get("n2"),
        "spare": grid["PowerProduction"] - grid["PowerConsumed"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", default=1, type=int)
    n = parser.parse_args().samples
    f.need(1 <= n <= 360, "Choose 1 to 360 samples")
    for i in range(n):
        if i:
            time.sleep(10)
        for retry in range(4):
            try:
                r = sample()
                break
            except FileExistsError:
                if retry == 3:
                    raise
                time.sleep(0.5)
        with (folder / "duty.jsonl").open("a") as log:
            log.write(json.dumps(r) + "\n")
        print(r["dispatch"], r["rate"], r["spare"], flush=True)
