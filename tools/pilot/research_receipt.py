"""Replay native HUB payments against Pioneer stock and live unlocks."""
import json
from pathlib import Path
from freight import fetch

ROOT = Path(__file__).resolve().parents[1] / "planner/runs/e1/commission"


def verify(rows, tech, unlocked):
    sid = tech['ID']
    if not tech["Purchased"]:
        raise ValueError("Purchase still pending")
    cost = {v["ClassName"]:v["TotalCost"] for v in tech["Cost"]}
    if not cost or any(amount <= 0 for amount in cost.values()):
        raise ValueError("Need positive costs")
    # Only consider the final on-site payment, after all staging.
    active = [i for i, r in enumerate(rows) if r['active']==sid]
    if not active:
        raise ValueError("No terminal readings for "+sid)
    end = active[-1]
    candidates = [i for i, r in enumerate(rows[:end]) if r["active"]==sid and r["docked"] and r["left"]==cost]
    if not candidates or any(rows[end]["left"].values()):
        raise ValueError("Missing endpoints")
    start = candidates[-1]
    if not any(not r["docked"] and r["active"]!=sid for r in rows[end+1:]):
        raise ValueError("No launch observation")
    for a,b in zip(rows[start:end], rows[start+1:end+1]):
        if b['time']<=a['time'] or b['active']!=sid or not b["docked"] or set(b["left"])!=set(cost):
            raise ValueError("Interrupted HUB payment")
        for code in set(cost)|set(a["bag"])|set(b["bag"]):
            paid = a["left"].get(code,0)-b["left"].get(code,0)
            if not 0<=paid<=cost.get(code,0) or b["left"].get(code,0)<0:
                raise ValueError("Cost ledger regression")
            if a["bag"].get(code,0)-b["bag"].get(code,0)!=paid:
                raise ValueError("Inconsistent bag payment "+code)
    recipes = {v["ID"]:v["Name"] for v in tech["Recipes"]}
    missing = set(recipes) - unlocked
    if missing or not recipes:
        raise ValueError("Unconfirmed recipes "+str(missing))
    return dict(milestone=sid,name=tech["Name"],debits=cost,recipes=recipes,
                start=rows[start]["time"],paid=rows[end]["time"])


if __name__=="__main__":
    if fetch("SessionInfo")["SessionName"]!="test":
        raise ValueError("Wrong world")
    ledger = [json.loads(r) for r in (ROOT/"hub-ledger.jsonl").read_text().splitlines()]
    unlocked = {v["ID"] for v in fetch("Recipes") if v["Unlocked"]}
    for tech in fetch("Schematics"):
        if tech["ID"] in ("Schematic_5-5_C","Schematic_7-2_C","Schematic_7-5_C","Schematic_8-1_C","Schematic_8-2_C","Schematic_8-4_C","Schematic_8-5_C") and tech["Purchased"]:
            receipt = verify(ledger, tech, unlocked)
            (ROOT/(tech["ID"]+".json")).write_text(json.dumps(receipt,indent=2)+"\n")
            print(receipt["name"],receipt["debits"],list(receipt["recipes"].values()))
