"""Compare deliveries against actual server factory ticks and elapsed world time."""
import json
from freight import ROOT
from math import isfinite


def report(rows):
    totals={}
    for k,goal in (("bauxite",120),("coal",60),("quartz",60)):
        units=0
        for first,last in zip(rows,rows[1:]):
            world=last["world"]-first["world"]
            factory=last["factoryTime"]-first["factoryTime"]
            a,b=first["counters"][k],last["counters"][k]
            if not (a["chain"]==b["chain"] and a["slots"]==b["slots"] and
                all(0<=s["at"]<s["slots"] for s in (a,b)) and 0<world and
                0<factory<=world*1.1 and isfinite(factory)):
                raise ValueError("Interrupted clock or chain on "+k)
            # Conservatively exclude an unobservable full revolution. Use
            # actual belt capacity at each sampled merger/lift outlet.
            maximum=factory*(1 if k=="coal" else 4.5)+3
            step=(b["at"]-a["at"])%a["slots"]
            if maximum>=a["slots"] or step>maximum:
                raise ValueError("Uncertain wrap on "+k)
            units+=step
        sim=rows[-1]["factoryTime"]-rows[0]["factoryTime"]
        world=rows[-1]["world"]-rows[0]["world"]
        if sim<60:raise ValueError("Need a factory minute")
        totals[k]=dict(moved=units,target=goal,perFactoryMinute=round(60*units/sim,2),
                       perWorldMinute=round(60*units/world,2))
    return dict(factorySeconds=round(sim,2), worldSeconds=round(world,2),
                simulationPace=round(sim/world,3), deliveries=totals)


if __name__=="__main__":
    records=[json.loads(r) for r in (ROOT/"p1-rates.jsonl").read_text().splitlines()]
    out=report(records)
    print(out)
    (ROOT/"p1-rate-receipt.json").write_text(json.dumps(out,indent=2)+"\n")
