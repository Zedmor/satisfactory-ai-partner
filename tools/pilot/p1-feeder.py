"""Read-only P1 feeder and L2 copper batch acceptance on the current test save."""
import argparse
import os
import json
import time
from pathlib import Path
from http.client import HTTPException
from freight import ROOT, TRAIN, STOPS, fetch, snapshot

machines = {m["id"] for m in json.loads((ROOT/"p1-installed.json").read_text())["machines"]}
poles = {"Build_PowerPoleMk1_C_"+str(i) for i in range(2147293498,2147293502)}
poles.add("Build_PowerPoleMk1_C_2147319973")
batch = {"Copper Ingot":300}


def sample():
    r = snapshot()
    running = {m["ID"]:m for m in fetch("Factory") if m["ID"] in machines}
    posts = {p["ID"]:p for p in fetch("PowerPoles") if p["ID"] in poles}
    r["posts"] = {k:[v["CircuitID"],v["Connections"]] for k,v in posts.items()}
    r["hall"] = {k:[m["PowerInfo"]["CircuitID"],m["PowerInfo"]["FuseTriggered"],
                    round(m["PowerInfo"]["PowerConsumed"],2),m["IsProducing"]] for k,m in running.items()}
    player, = [v for v in fetch("Player") if v["Name"] == os.getenv("PIONEER_NAME", v["Name"])]
    r["hp"] = round(player["PlayerHP"], 1)
    return r


def check(rows):
    stages = []
    min_reserve = float("inf")
    gaps = []
    for i,r in enumerate(rows):
        if i:
            gap = r["time"]-rows[i-1]["time"]
            if gap <= 0 or gap >= 30 or r["game"] < rows[i-1]["game"]:
                raise ValueError("sampling or clock fault")
            gaps.append(gap)
        if r["train"]!=TRAIN or r["derailed"] or r["fuse"] or r["drive"]!="SDLE_NoError" or r["path"]!="PDE_NoError":
            raise ValueError("freight or fuse fault")
        if r["status"]!="Parked" and r["schedule"]!=STOPS:
            raise ValueError("route changed")
        if set(r["hall"])!=machines or len(machines)!=9 or any(c!=3 or f for c,f,_,_ in r["hall"].values()):
            raise ValueError("plant circuit fault")
        if set(r["posts"])!=poles or any(c!=3 or n<(3 if k.endswith("19973") else 2) for k,(c,n) in r["posts"].items()):
            raise ValueError("feeder circuit fault")
        min_reserve=min(min_reserve, r["available"]-r["draw"])
        if min_reserve<171:
            raise ValueError("insufficient spare capacity")
        p=r["pos"]
        ok=[r["docks"][0]==batch and r["cars"]==[{},{}],
            -690<p[1]<450 and r["speed"]>5 and r["cars"]==[{},{}],
            abs(p[1]+848)<3 and r["docking"]=="TDS_Docked",
            -690<p[1]<450 and r["speed"]< -5 and r["cars"]==[batch,{}] and not r["docks"][0],
            abs(p[1]-584)<3 and r["docking"]=="TDS_Docked" and r["cars"]==[batch,{}],
            r["docks"]==[{},{"Screws":300},{},{"Concrete":226,**batch}] and r["cars"]==[{},{}]]
        if len(stages)<len(ok) and ok[len(stages)]:
            stages.append(r["game"])
    return dict(samples=len(rows),events=stages,spare_min_MW=round(min_reserve,1),
                largest_gap_s=round(max(gaps or [0]),1),pass_trial=len(stages)==6)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("path",type=Path)
    parser.add_argument("--record",action="store_true")
    args=parser.parse_args()
    if args.record:
        log=[]
        end=time.monotonic()+750
        with args.path.open("x") as stream:
            while time.monotonic()<end:
                try:
                    row=sample()
                except (OSError,HTTPException) as e:
                    print(e,flush=True)
                    time.sleep(1)
                    continue
                log.append(row)
                stream.write(json.dumps(row)+"\n")
                stream.flush()
                info=check(log)
                if info["pass_trial"]:
                    break
                time.sleep(1.2)
    result=check([json.loads(line) for line in args.path.read_text().splitlines()])
    print(result)
    if not result["pass_trial"]:
        raise SystemExit("Incomplete copper delivery")
