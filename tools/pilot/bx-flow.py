"""Record the first L-03 run. No native game actions."""
import json
import sys
import time
from freight import ROOT, fetch, goods

def measure():
    session=fetch("SessionInfo")
    assert session["SessionName"]=="test" and not session["IsPaused"]
    miner,=[q for q in fetch("Extractor") if q["ID"]=="Build_MinerMk2_C_2146704209"]
    store,=[q for q in fetch("StorageInv") if q["ID"]=="Build_StorageContainerMk1_C_2146664937"]
    factory={q["ID"]:q for q in fetch("Factory")}
    grids=fetch("Power")
    power={}
    for n in (1,3):
        row,=[g for g in grids if n in g['AssociatedCircuits']]
        assert not row['FuseTriggered']
        power[n]=round(row["PowerCapacity"]-row["PowerConsumed"],2)
    def stacks(values):
        return {q["Name"]:q["Amount"] for q in values}
    def machine(suffix):
        q=factory["Build_OilRefinery_C_"+suffix]
        return {"in":stacks(q["InputInventory"]),"out":stacks(q["OutputInventory"]),
                "active":q["IsProducing"],"rate":round(q["production"][0]["CurrentProd"],2)}
    return dict(time=time.time(),game=session["TotalPlayDuration"],spare=power,
                buffer=goods(store).get("Bauxite",0),miner=miner["production"][0]["Amount"],
                rate=round(miner["production"][0]["CurrentProd"],2),alumina=machine("2147319993"),scrap=machine("2147319992"))

def acceptance():
    flow=[json.loads(line) for line in (ROOT/'bx-flow.jsonl').read_text().splitlines()]
    ticks=[json.loads(line) for line in (ROOT/'bx-ticks.jsonl').read_text().splitlines()]
    start,end=ticks[0],ticks[-1]
    assert all(0 < b["sim"]-a["sim"]<20 and 0 < b["time"]-a["time"]<25
               and 0<=b["lead"]-a["lead"]<50 and 0<=b["tail"]-a["tail"]<50
               for a,b in zip(ticks,ticks[1:]))
    elapsed=end["sim"]-start["sim"]
    assert elapsed>=120 and all(t["works"]["running"]==1 for t in ticks)
    count=end["lead"]-start["lead"]
    assert count>0 and abs(count-(end["tail"]-start["tail"]))<=2
    initial=next(r for r in flow if r['alumina']['in'].get('Bauxite',0)>0)
    final=next(r for r in flow if r['time']>initial['time'] and r['scrap']['in'].get('Alumina Solution',0)>=49.9)
    rate=60*count/elapsed
    result=dict(firstOre=initial["time"],scrapTankFull=final["time"],windowWorldSeconds=elapsed,
                windowWallSeconds=end["time"]-start["time"],delivered=count,
                orePerWorldMinute=rate,orePerWallMinute=60*count/(end["time"]-start["time"]),
                target=120,steadyProductionVerified=False,
                observedMinSpareMW={c:min(r["spare"][c] for r in flow) for c in ("1","3")})
    (ROOT/'bx-first-run.json').write_text(json.dumps(result,indent=1)+'\n')
    return result

if __name__=="__main__":
    if sys.argv[1:]==["--verify"]:
        print(acceptance())
        sys.exit()
    for i in range(int(sys.argv[1]) if len(sys.argv)>1 else 1):
        v=measure()
        with (ROOT/'bx-flow.jsonl').open("a") as f:
            print(json.dumps(v),file=f)
        if i%10==0: print(v,flush=True)
        time.sleep(3)
