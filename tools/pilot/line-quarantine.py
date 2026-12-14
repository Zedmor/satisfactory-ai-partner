"""Move foreign stacks from three identified live buffers to the user's isolated storage.
No belt connection changes. Never deposit a stack from the player's existing inventory.
"""
from pathlib import Path
import json
import sys
import time
import actions
from freight import fetch

HOLD="Build_StorageContainerMk2_C_2147326159"
SOURCE="Build_StorageContainerMk1_C_"
JOBS={
    "2143720648":("CopperSheet", {"Gift","Coal","GenericBiomass","SteelIngot","OreBauxite"}),
    "2147057848":("CopperSheet", {"Gift","Coal","GenericBiomass","SteelIngot","OreBauxite"}),
    "2146966135":("Motor", {"CopperIngot","IronPlate","CopperSheet"}),
}
LOG=Path(__file__).resolve().parents[1]/"planner/runs/e1/survey/recovery.jsonl"

def wh(op,**kw):
    return actions.call("warehouse",session="test",op=op,**kw)

def safe():
    st=actions.status()
    if st['session']!="test" or st["health"]!=100 or st["paused"] or st["mode"]!="foot" or st["speed_cm_s"]>=1:
        raise RuntimeError("Check Pioneer")
    if actions.epoch_scope.get() is None:
        actions.epoch_scope.set(st["epoch"])
    if any(v["connected"] for v in wh("sockets",target=HOLD).values()):
        raise RuntimeError("Storage no longer isolated")

def move(target,code,slot=None):
    store=target==HOLD
    opts=dict(kind="storage",target=target,item=code,remote=True,store=store)
    if slot is not None:opts["slot"]=slot
    plan=wh("supply",**opts)
    opts.update(slot=plan["slot"],expected_source=plan["source"],expected_dest=plan["destination"],commit=True)
    receipt=wh("supply",**opts)
    with LOG.open("a")as f:
        print(json.dumps(dict(time=time.time(),deposit=store,**receipt)),file=f)
    return receipt

def stock():
    return {v["ID"]:{item["ClassName"]:item["Amount"] for item in v["Inventory"]} for v in fetch("StorageInv")}

def scan():
    stores=stock()
    if HOLD not in stores:raise ValueError("Missing destination")
    for suffix,(valid,extra) in JOBS.items():
        name=SOURCE+suffix
        items=stores[name]
        if items.get("Desc_"+valid+"_C",0)<1: raise ValueError("Changed store")
        for code,n in items.items():
            if code=="Desc_"+valid+"_C":continue
            if code not in {"Desc_"+c+"_C" for c in extra}:raise ValueError("Unknown material "+code)
            yield name,code,n

def clean(commit):
    safe()
    if not commit:
        print(list(scan()))
        return
    for i in range(18):
        entry=next(scan(),None)
        if not entry:return
        name,code,n=entry
        safe()
        if wh("bag")["free"]<2:raise RuntimeError("Check backpack")
        taken=move(name,code)
        stored=move(HOLD,code,taken["dest"])
        if stored["moved"]!=taken["moved"] or stored["source"]-stored["moved"]!=taken["destination"]:
            raise RuntimeError("Check physical stock before retry")
        print(name[-6:],code,stored["moved"],flush=True)
    raise RuntimeError("Check incoming belts")

if __name__=="__main__":
    clean(sys.argv[1:]==["--collect"])
