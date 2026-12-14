"""Check each of the nine Works machines and measured grid margin under load.
FRM rates are machine productivity. Compare with freight receipts separately.
"""
import sys
import time
import json
from collections import Counter

from freight import ROOT, fetch


def rates():
    info = fetch("SessionInfo")
    if info["SessionName"] != "test" or info["IsPaused"]:
        raise ValueError("Select the operating world")
    machines = {m["ID"].split("_")[-1]:m for m in fetch("Factory")}
    plant = [machines["214731"+str(s)] for s in (9993,9992,9884,9883,9882,9753,9752,9751,9596)]
    group, = [g for g in fetch("Power") if 3 in g["AssociatedCircuits"]]
    if group["FuseTriggered"] or any(m["PowerInfo"]["CircuitGroupID"]!=group["CircuitGroupID"] for m in plant):
        raise ValueError("Check feeder")
    row = dict(time=time.time(), game=info["TotalPlayDuration"], spare=round(group["PowerCapacity"]-group["PowerConsumed"],1))
    for key, slot, field in [("in","ingredients","CurrentConsumed"),("out","production","CurrentProd")]:
        amounts=Counter()
        for m in plant:
            for v in m[slot]:
                amounts[v["Name"]]+=v[field]
        row[key]={k:round(v,3) for k,v in amounts.items()}
    return row


def check(rows):
    if len(rows)<2 or rows[-1]["game"]-rows[0]["game"]<180:
        raise ValueError("Need three play minutes")
    if any(not(0<b["time"]-a["time"]<35 and 0<b["game"]-a["game"]<35) for a,b in zip(rows,rows[1:])):
        raise ValueError("Telemetry interruption")
    mins={}
    for key,targets in [
        ("in",{"Bauxite":120, "Coal":60, "Raw Quartz":60, "Copper Ingot":10, "Water":180}),
        ("out",{"Water":60, "Alumina Solution":120, "Silica":150, "Aluminum Scrap":180,
                "Aluminum Ingot":120, "Alclad Aluminum Sheet":30, "Aluminum Casing":60})]:
        mins[key]={k:min(r[key][k] for r in rows) for k in targets}
        for name,goal in targets.items():
            if mins[key][name]<goal-.05:
                raise ValueError(f"{key} · {name} {mins[key][name]} below {goal}")
    spare=min(r["spare"] for r in rows)
    if spare<=0:raise ValueError("Grid overloaded")
    return dict(samples=len(rows), start=rows[0]["game"],end=rows[-1]["game"],minFRM=mins,minSpareMW=spare,
                basis="Machine productivity per factory minute. Freight and wall-clock rates measured separately.")


if __name__=="__main__":
    path=ROOT/"p1-commission.jsonl"
    mode=sys.argv[1:]
    if mode in (["--verify"],["--extend"]):
        rows=[json.loads(line) for line in path.read_text().splitlines()]
    else:
        rows=[]
    if mode!=["--verify"]:
        with path.open("a" if mode==["--extend"] else "x") as f:
            for i in range(100):
                if rows and rows[-1]["game"]-rows[0]["game"]>=180:
                    break
                if rows:time.sleep(max(0,rows[-1]["time"]+10-time.time()))
                try:
                    row=rates()
                except OSError:
                    time.sleep(1)
                    row=rates()
                rows.append(row)
                print(json.dumps(row),file=f,flush=True)
    result=check(rows)
    (ROOT/"p1-commission.json").write_text(json.dumps(result,indent=2)+"\n")
    print(result)
