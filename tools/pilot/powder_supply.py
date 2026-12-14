"""Finite W1 copper order for the installed C6 powder line."""

import contextlib
import json
import time

import foreman as f

KEY = "powder_order"
HUB = "Build_StorageContainerMk2_C_2147267558"
LINE = "Build_ConstructorMk1_C_2147230559"
SOURCES = {
    "Build_SmelterMk1_C_" + str(i)
    for i in (2146108470, 2146108469, 2146108468, 2146108369)
}


def move(db, job, send, command, play):
    f.need(
        command in ("stage", "feed")
        and not job.get("pending")
        and not db.in_transaction,
        "Outstanding copper receipt",
    )
    limit = min(60, job["staged"] - job["fed"])
    if command == "stage":
        if job["staged"] + 100 > job["cap"] or limit < 0:
            return
    elif limit < 10:
        return
    args = {"command": command, "limit": limit}
    q = send(**args)
    if q.get("wait"):
        return q["wait"]
    n = q["quantity"]
    if command == "stage":
        f.need(
            q["from"] in SOURCES
            and q["to"] == HUB
            and q["source"] == n == 100
            and q["before"] < 320,
            "Stage quote",
        )
    else:
        f.need(
            q["from"] == HUB
            and q["to"] == LINE
            and 10 <= n <= limit
            and q["source"] - n >= 182
            and q["before"] + n <= 100,
            "Feed quote",
        )
    if f.paused(db):
        return "paused"
    job["pending"] = {"command": command, "quote": q, "at": int(time.time())}
    f.setting(db, KEY, json.dumps(job))
    args.update({k: q[k] for k in ("from", "slot", "quantity", "source")})
    r = send(**args, commit=True, confirm="C6-" + command)
    if not r.get("wait"):
        f.need(
            r["moved"] == n
            and r["after"] == r["before"] + n
            and r["from"] == q["from"]
            and r["to"] == q["to"],
            "Check copper receipt",
        )
        job["staged" if command == "stage" else "fed"] += n
        job[command] = r
        job["play"] = play
    job["pending"] = None
    f.setting(db, KEY, json.dumps(job))
    return r.get("wait")


def run(db, api):
    row = db.execute("select v from settings where key=?", (KEY,)).fetchone()
    if not row or f.paused(db):
        return
    job = json.loads(row[0])
    if not job.get("enabled"):
        return
    if job.get("pending"):
        return "Inspect copper receipt"
    f.need(0 <= job["fed"] <= job["staged"] <= job["cap"] <= 20000, "Copper order")
    if job["fed"] == job["cap"]:
        return
    if f.get(db, "p4-pasta")["state"] != "waiting":
        return
    session = api("getSessionInfo")
    if session["SessionName"] != f.SESSION or session["IsPaused"]:
        return
    play = session["TotalPlayDuration"]
    f.need(play >= job["play"], "Check copper save clock")
    (grid,) = [g for g in api("getPower") if g["AssociatedCircuits"] == [3]]
    if (
        grid["FuseTriggered"]
        or grid["BatteryPercent"] < 95
        or grid["PowerCapacity"] - grid["PowerConsumed"] < 200
    ):
        return
    (elevator,) = api("getSpaceElevator")
    if elevator["ID"] != "Build_SpaceElevator_C_2147315430":
        return
    parts = [
        p for p in elevator["CurrentPhase"] if p["ClassName"] == f.NORTH["p4-pasta"][0]
    ]
    if (
        len(parts) != 1
        or parts[0]["TotalCost"] != 100
        or not 0 < parts[0]["RemainingCost"] <= 100
    ):
        return
    (dock,) = [
        v
        for v in api("getStorageInv")
        if v["ID"] == "Build_StorageContainerMk2_C_2147230557"
    ]
    f.need(
        all(i["ClassName"] == "Desc_CopperDust_C" for i in dock["Inventory"]),
        "Check C6 dock",
    )
    if sum(i["Amount"] for i in dock["Inventory"]) >= parts[0]["RemainingCost"] * 200:
        return
    (line,) = [v for v in api("getFactory") if v["ID"] == LINE]
    if line["Recipe"] != "Copper Powder" or line["ManuSpeed"] != 100:
        return
    import actions

    with actions.bridge() as client, contextlib.ExitStack() as stack:
        stack.callback(actions.client_scope.reset, actions.client_scope.set(client))
        st = actions.status()
        if not f.freight_ready(st) or st["epoch"] != job["epoch"]:
            return "Recheck copper order after reload"
        stack.callback(actions.epoch_scope.reset, actions.epoch_scope.set(st["epoch"]))

        def send(**kwargs):
            return actions.call(
                "warehouse", op="powder_share", session=f.SESSION, **kwargs
            )

        move(db, job, send, "stage", play)
        move(db, job, send, "feed", play)
