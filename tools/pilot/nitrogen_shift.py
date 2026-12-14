"""Return N3 to its continuous rate after a finite stored-nitrogen run."""

import contextlib
import json
import time

import foreman as f

KEY = "nitrogen_shift"
N2 = "Build_Blender_C_2146934711"
N3 = "Build_Blender_C_2145915192"
TANK = "Build_IndustrialTank_C_2145915065"
MINUTES = 220


def observe(api):
    game = api("getSessionInfo")
    f.need(game["SessionName"] == f.SESSION and not game["IsPaused"], "Check world")
    units = {m["ID"]: m for m in api("getFactory")}
    n2, n3 = units[N2], units[N3]
    (tank,) = [v for v in api("getFluidBuffer") if v["ID"] == TANK]
    (grid,) = [v for v in api("getPower") if v["AssociatedCircuits"] == [3]]
    f.need(
        n2["Recipe"] == "Fused Modular Frame"
        and n3["Recipe"] == "Cooling System"
        and all(v["PowerInfo"]["CircuitID"] == 3 for v in (n2, n3))
        and tank["Fluid"] == "Nitrogen Gas"
        and 0 <= tank["Content"] <= 2400.01,
        "Check N2 and N3",
    )
    held = {i["Name"]: i["Amount"] for i in n3["InputInventory"]}
    return {
        "at": time.time(),
        "play": game["TotalPlayDuration"],
        "gas": tank["Content"],
        "inlet": held.get("Nitrogen Gas", 0),
        "sinks": held.get("Heat Sink", 0),
        "frames": n2["ManuSpeed"],
        "cooling": n3["ManuSpeed"],
        "mw": sum(v["PowerInfo"]["PowerConsumed"] for v in (n2, n3)),
        "rate": n3["production"][0]["CurrentProd"],
        "spare": grid["PowerCapacity"] - grid["PowerConsumed"],
        "battery": grid["BatteryPercent"],
        "discharge": grid["BatteryOutput"],
        "trip": grid["FuseTriggered"],
    }


def reason(start, row, issued):
    f.need(row["play"] >= start, "Check save before changing rate")
    if row["play"] - start >= 60 * MINUTES:
        return "end of shift"
    if all(issued[k] == f.P4_LANES[k][3] for k in ("T1cool", "T2cool")):
        return "order issued"
    if row["gas"] < 900 or row["sinks"] < 36:
        return "N3 reserve"
    if (
        abs(row["frames"] - 10) > 0.01
        or row["trip"]
        or row["spare"] < 150
        or row["battery"] < 99
        or row["discharge"] > 0
    ):
        return "power margin"


def service(db, api):
    state = db.execute("select v from settings where key=?", (KEY,)).fetchone()
    if not state or f.paused(db):
        return
    shift = json.loads(state[0])
    if shift.get("closed"):
        return
    if shift.get("pending"):
        return "Inspect N3 shift receipt"
    ledger = json.loads(
        db.execute("select v from settings where key='phase4_lots'").fetchone()[0]
    )
    if ledger["epoch"] != shift["epoch"] or ledger.get("pending"):
        return "Review N3 shift after freight"
    if api("getSessionInfo")["IsPaused"]:
        return
    row = observe(api)
    cause = reason(shift["start"], row, ledger["issued"])
    if not cause:
        return
    import actions

    with actions.bridge() as client, contextlib.ExitStack() as stack:
        stack.callback(actions.client_scope.reset, actions.client_scope.set(client))
        st = actions.status()
        if not f.freight_ready(st) or st["epoch"] != shift["epoch"]:
            return "Review N3 shift after reload"
        stack.callback(actions.epoch_scope.reset, actions.epoch_scope.set(st["epoch"]))

        def send(**kw):
            return actions.call(
                "warehouse",
                session=f.SESSION,
                op="nitrogen_shift",
                unit="cooling",
                target=N3,
                **kw,
            )

        q = send()
        f.need(
            q["actor"] == N3
            and abs(q["clock"] - 0.55) < 0.0001
            and abs(q["pending"] - 0.55) < 0.0001,
            "Inspect N3 clock",
        )
        if f.paused(db):
            return
        shift.update(pending=True, reason=cause, end=row)
        f.need(not db.in_transaction, "Check N3 journal")
        f.setting(db, KEY, json.dumps(shift))
        receipt = send(commit=True, mode="normal", confirm="N-cooling-normal")
        f.need(
            receipt["actor"] == N3 and receipt["requested"] == 0.5, "Inspect N3 receipt"
        )
        shift.update(closed=True, pending=False, receipt=receipt)
        f.setting(db, KEY, json.dumps(shift))
        db.execute(
            "insert into events values('p4-rockets','waiting',?,unixepoch())",
            ("N3 requested 50% · " + cause,),
        )


def collect():
    """Capture the installed duty test without issuing any commands."""
    import argparse
    import sqlite3
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Observe N3 dispatch, gas and power")
    parser.add_argument("output", type=Path)
    parser.add_argument("--samples", type=int, default=100)
    args = parser.parse_args()
    f.need(2 <= args.samples <= 360, "Check test length")
    with (
        contextlib.closing(
            sqlite3.connect((f.HOME / "jobs.sqlite").as_uri() + "?mode=ro", uri=True)
        ) as db,
        args.output.open("x") as stream,
    ):

        def order():
            return db.execute(
                "select v from settings where key='phase4_lots'"
            ).fetchone()[0]

        shift = json.loads(
            db.execute("select v from settings where key=?", (KEY,)).fetchone()[0]
        )
        for i in range(args.samples):
            api = f.api_cache()
            original = order()
            ledger = json.loads(original)
            f.need(
                ledger["epoch"] == shift["epoch"] and not f.paused(db), "Check session"
            )
            row = observe(api)
            bins = {v["ID"]: v["Inventory"] for v in api("getStorageInv")}
            machines = {m["ID"]: m for m in api("getFactory")}
            row.update(
                dock=sum(
                    i["Amount"] for i in bins["Build_StorageContainerMk2_C_2145915062"]
                ),
                issued=sum(ledger["issued"][k] for k in ("T1cool", "T2cool")),
                out=sum(
                    i["Amount"]
                    for i in machines["Build_AssemblerMk1_C_2145915289"][
                        "OutputInventory"
                    ]
                ),
                online=[
                    machines[k]["IsProducing"]
                    for k in (
                        N3,
                        "Build_ManufacturerMk1_C_2147123396",
                        "Build_ManufacturerMk1_C_2147442669",
                        "Build_HadronCollider_C_2146913520",
                    )
                ],
            )
            if not ledger.get("pending") and order() == original:
                print(json.dumps(row), file=stream, flush=True)
            if i + 1 < args.samples:
                time.sleep(5)


if __name__ == "__main__":
    collect()
