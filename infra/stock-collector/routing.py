"""Join current inventories to the last verified belt survey without moving stock."""

import json
from collections import Counter, defaultdict
from pathlib import Path

from operations import BAYS, SITES, coords, inventory

SURVEY = json.loads(Path(__file__).with_name("routing.json").read_text())
BAY = {b["code"]: b for b in BAYS}
NOTES = {
    "STO7": "C1 floor 7,500 · bypass to MFR7 first",
    "STO8": "C1 floor 7,500 · preserve the splitter manifold",
    "STO13": "Rubber · retain consumer priority",
    "STO14": "Plastic · retain consumer priority",
    "STO16": "Circuit boards · used by R2 and board control",
    "STO17": "BX outpost · feeds aluminum",
    "STO18": "Fuel pickup · keep local access",
    "STO19": "Check for manual use",
    "STO20": "Elevator inlet · keep",
}


def audit(fetch, report):
    assets = SURVEY["assets"]
    survey = {(r["id"], r["code"]): r for r in SURVEY["sources"]}
    states = {b["code"]: b for b in report["bays"]}
    qty = defaultdict(Counter)
    labels = {}
    bins = []
    output = []
    for r in fetch("/getStorageInv"):
        key = r["ID"]
        n = assets.get(key, {})
        site, place = SITES.get(key, ("Other", ""))
        bucket = (
            "outside"
            if site != "HM-1"
            else "overflow"
            if "Overflow" in place
            else "other_hub"
            if key not in ACTIVE
            else "assigned"
        )
        for i in r["Inventory"]:
            code = i["ClassName"]
            qty[code][bucket] += i["Amount"]
            labels[code] = i["Name"]
        if r["ClassName"] != "Build_StorageContainerMk1_C":
            continue
        tag = n.get("tag", "Unsurveyed")
        note = NOTES.get(
            tag, "Bypass consumers first" if n.get("to") else "Review for migration"
        )
        if n.get("returnDock"):
            note = f"{place} → HM-1"
        bins.append(
            {
                "tag": tag,
                "xyz": coords(r),
                "contents": inventory(r["Inventory"]),
                "up": n.get("from"),
                "down": n.get("to"),
                "pickup": n.get("reserve"),
                "note": note,
            }
        )
    for r in fetch("/getFactory") + fetch("/getExtractor"):
        key = r["ID"]
        n = assets.get(key, {})
        for i in r.get("production", []):
            code = i["ClassName"]
            labels[code] = i["Name"]
            data = survey.get((key, code))
            if data and not data["solid"]:
                route = "Pipe only"
            elif not data:
                route = "Resurvey"
            elif data.get("transfer"):
                route = "Via " + data["transfer"]
            elif data["belt"]:
                route = "Belt to HM-1"
            elif n.get("pickup") == code and SURVEY["enabled"]:
                route = "Collector"
            elif code not in BAY:
                route = "No bay"
            else:
                route = "No direct pickup"
            buffer = r.get("OutputInventory", r["production"])
            onhand = sum(p["Amount"] for p in buffer if p["ClassName"] == code)
            full = any(
                p["Amount"] >= p["MaxAmount"] > 0
                for p in buffer
                if p["ClassName"] == code
            )
            qty[code]["buffer"] += onhand
            qty[code]["machines"] += 1
            qty[code]["full"] += int(full)
            output.append(
                {
                    "tag": n.get("tag", key),
                    "xyz": coords(r),
                    "item": i["Name"],
                    "code": code,
                    "route": route,
                    "rate": i["CurrentProd"],
                    "held": onhand,
                    "full": full,
                    "down": n.get("to")
                    if route not in ("Resurvey", "Pipe only")
                    else None,
                    "sink": (
                        ", ".join(SURVEY["centralSinks"])
                        if data.get("transfer")
                        else data.get("waste")
                    )
                    if data
                    else None,
                }
            )
    coverage = []
    for code in labels.keys() | states.keys():
        q = qty[code]
        b = states.get(code, {})
        if (
            not b
            and not q["outside"]
            and not q["overflow"]
            and not q["other_hub"]
            and not any(v["code"] == code and v["route"] != "Pipe only" for v in output)
        ):
            continue
        coverage.append(
            {
                "code": code,
                "item": b.get("item") or labels.get(code),
                "bay": b.get("bay"),
                "goal": b.get("goal"),
                "ready": b.get("qty"),
                "state": b.get("state", "No bay"),
                "outside": q["outside"],
                "overflow": q["overflow"],
                "other_hub": q["other_hub"] + q["assigned"] - (b.get("qty") or 0),
                "machines": q["machines"],
                "full": q["full"],
                "buffer": q["buffer"],
            }
        )
    return {
        "surveyed": SURVEY["surveyed"],
        "sinks": SURVEY["disposal"],
        "central": SURVEY["centralSinks"],
        "bins": bins,
        "output": output,
        "coverage": coverage,
    }


ACTIVE = {v for b in BAYS for v in b["bins"]}
