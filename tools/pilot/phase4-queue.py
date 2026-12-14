"""Bind live Phase 4 prerequisites. Read-only game access, no purchases."""
import json
import fcntl
from collections import Counter
import foreman as f

TARGETS = [
    ("logistics", "7-2", 69, ["ConveyorBeltMk5", "ConveyorLiftMk5"], ["p4-logistics-kit"]),
    ("control", "7-5", 71, ["RadioControlUnit", "SpaceElevatorPart_7", "Blender"], ["p4-control-kit"]),
    ("rods", "8-1", 76, ["ElectromagneticControlRod", "SpaceElevatorPart_6"], ["p1-live"]),
    ("advanced", "8-2", 77, ["HeatSink", "CoolingSystem", "FusedModularFrame"], ["p4-control"]),
    ("leading", "8-4", 82, ["MotorTurbo", "SpaceElevatorPart_8"], ["p4-advanced"]),
    ("particle", "8-5", 87, ["CopperDust", "HadronCollider", "PressureConversionCube", "SpaceElevatorPart_9"], ["p4-leading"]),
]


def radio_bill(root):
    # Physical stamps only. The field feeds and Tier 8 payment are separate.
    files = [(root/"survey/stamps.json","schedule",16),
             (root/"production/F-R1/frame.json","tiles",8)]
    if not all(p.is_file() for p,_,_ in files):
        return None
    bill = Counter()
    for p, key, count in files:
        plan = json.loads(p.read_text())
        f.need(len(plan[key])==count,"Check R1 stamp count")
        batch = Counter()
        for tile in plan[key]:
            f.need(all(type(n) is int and n>0 for n in tile["cost"].values()),"Invalid tile bill")
            batch.update(tile["cost"])
        f.need(dict(batch)==plan["cost"],"R1 stamp costs changed")
        bill.update(batch)
    return dict(bill)


def bind(db, api):
    f.stability_watch(db)
    info = api("getSessionInfo")
    f.need(info["SessionName"] == "test" and not info["IsPaused"], "Check loaded world")
    schematics = {v["ID"]:v for v in api("getSchematics")}
    f.need(f.get(db,"p1-live")["state"]=="done", "Verify P1 first")
    root=f.RUN.parent/"r1"
    radio=radio_bill(root)
    if radio:
        kit=f.get(db,"p4-radio-kit")
        title="R1 hall and support frames · 24 placements"
        paid=root/"commission/r1-asbuilt.json"
        combined=root/"commission/works.json"
        original=radio
        if paid.exists() and combined.exists():
            frames=json.loads((root/"production/F-R1/frame.json").read_text())
            saved=json.loads(paid.read_text())["stamps"]
            for piece in frames["tiles"]:
                hits=[s for s in saved if s["name"]=="HUB-"+piece["name"]]
                f.need(len(hits)==1 and hits[0]["cost"]==piece["cost"] and hits[0]["objects"]==35,
                       "Verify each R1 support before crediting its materials")
            works=json.loads(combined.read_text())
            remaining=Counter(original)-Counter(frames["cost"])
            remaining.update(Desc_Cable_C=12,Desc_IronPlate_C=16)
            f.need(works["cost"]==dict(remaining) and works["bridge"]["belt"]==20 and
                   works["bridge"]["power"]==4, "Check combined R1 hall bill")
            title="R1 hall with belt joins and wiring · frames installed"
            radio=works["cost"]
            if (root/"commission/placed-Works.json").exists():
                issued=json.loads((root/"commission/lit.json").read_text())
                payment=json.loads((root/"commission/placed-Works.json").read_text())
                remaining.update(Desc_Cable_C=48)
                f.need(issued["cost"]==payment["delta"]==dict(remaining),"Confirm R1 lighting debit")
        if not kit:
            f.add(db,"p4-radio-kit",title,73,
                  "kit",radio,["p1-live"])
        elif kit["state"] in ("waiting","queued") and radio!=original and json.loads(kit["params"])==original:
            db.execute("update jobs set title=?,params=? where id='p4-radio-kit'",(title,json.dumps(radio)))
            f.set_state(db,"p4-radio-kit","waiting","Frames verified in save. Recount assembled hall.")
        else:
            f.need(json.loads(kit["params"])==radio,"Review revised R1 bill before restaging")
    for name, number, rank, rewards, deps in TARGETS:
        key = "p4-" + name
        tech = schematics["Schematic_" + number + "_C"]
        if name=="rods" and not tech["Purchased"] and not f.get(db,key+"-kit"):
            bill={v["ClassName"]:v["TotalCost"] for v in tech["Cost"]}
            f.need(bill=={"Desc_ComputerSuper_C":50,"Desc_ModularFrameHeavy_C":200,
                          "Desc_Cable_C":1000,"Desc_Cement_C":2000},"Check Tier 8 payment")
            # This parallel check tracks physical stock only. The milestone
            # stays independent so earlier partial payments cannot block it.
            f.add(db,key+"-kit","Tier 8 payment plus building reserve",rank-2,
                  "kit",{**bill,"Desc_Cable_C":1400,"Desc_Cement_C":3000},["p1-live"])
        params = {"id":tech["ID"], "recipes":["Recipe_"+r+"_C" for r in rewards]}
        f.need(set(params["recipes"]) <= {v["ID"] for v in tech["Recipes"]}, "Check current rewards")
        if name in ("logistics", "control"):
            # The terminal accepts either milestone first. Keep the warehouse
            # reserve thresholds and count staged stacks on the Pioneer once.
            kit = f.get(db, key+"-kit")
            f.need(kit is not None, "Configure project stock targets first")
            if kit["kind"] == "stock" and kit["state"] in ("waiting", "queued"):
                stock = json.loads(kit["params"])
                bill = {v["ClassName"]:stock[v["Name"]] for v in tech["Cost"]}
                f.need(len(bill)==len(stock) and all(bill[v["ClassName"]]>=v["TotalCost"] for v in tech["Cost"]), "Check order")
                db.execute("update jobs set rank=?,requires=?,kind='kit',params=? where id=?",
                    (rank-1,json.dumps(["p1-live"]),json.dumps(bill),key+"-kit"))
                f.set_state(db,key+"-kit","waiting","Recheck staged material and building reserves")
        row = f.get(db,key)
        if not row:
            f.add(db,key,tech["Name"],rank,"milestone",params,deps)
        elif row["kind"]=="field" and row["state"] in ("queued","waiting"):
            f.need(json.loads(row["requires"])==deps,"Check manual dependencies")
            db.execute("update jobs set rank=?,kind='milestone',params=? where id=?", (rank,json.dumps(params),key))
            f.set_state(db,key,"waiting","Verify actual purchase and recipes")
    for key, title, rank, reason, deps in [
        ("p4-south-g3", "G3 south fuel generation", 65,
         "Verify isolated coal and water reserves, 270 crude and 60 fuel per factory minute, all three generators and main grid margin.", ["p1-live"]),
        ("p4-nitrogen", "N1 pure nitrogen well and P1 supply", 79,
         "Survey the pipeline to P1, allow 150 MW for the pressurizer and verify delivered flow before connecting both blenders.", ["p4-advanced", "p4-radio"]),
        ("p4-radio", "R1 crystal and radio control hall", 78,
         "Allow 151 MW including lights, reserve the silica feed and verify 2 computers and 2 radio control units per factory minute.", ["p4-south-g3", "p4-control"]),
        ("p4-resin", "Recover polymer resin for electronics", 67,
         "Measure dependable resin overflow and water, confirm grid headroom, then verify sustained net plastic delivery.", ["p1-live"]),
        ("p4-mfg", "E1 magnetic field generators", 79,
         "Verify the rod and framework supplies, then measure delivery to the elevator.", ["p4-rods"]),
        ("p4-rockets", "Thermal propulsion rockets", 84,
         "Verify modular engine, cooling, fused frame and turbo motor supply and delivery.", ["p4-leading"]),
        ("p4-pasta", "Nuclear pasta", 89,
         "Prove copper powder, cube supply and peak accelerator power before confirming delivery.", ["p4-particle"]),
        ("p4-elevator", "Deliver Phase 4 and launch the elevator", 91,
         "Read the elevator ledger after the launch and verify the Phase 5 transition.",
         ["p4-ads", "p4-mfg", "p4-rockets", "p4-pasta"]),
    ]:
        if not f.get(db,key):
            f.add(db,key,title,rank,"field",{"reason":reason},deps)
    w1 = root.parent/"w1/commission/w1-asbuilt.json"
    if w1.is_file():
        verified=json.loads(w1.read_text())
        f.need(sum(s["objects"] for s in verified["stamps"])==1046 and len(verified["machines"])==19 and
               verified["Feed"]["routes"]==1 and len(verified["grid"])==3, "Check W1 acceptance")
        if not f.get(db,"p4-wiring"):
            f.add(db,"p4-wiring","Supply E1 control units and wiring",65,"field",
                  dict(reason="Verify 5 wiring/min and 1 Adaptive Control Unit/min. Protect motors and computers."))
        db.execute("UPDATE jobs SET params=json_set(params,'$.w1',json('true')) WHERE id='p4-wiring' AND kind='field'")
    c1 = root.parent/"c1/commission/c1-asbuilt.json"
    if (root.parent/"e1/commission/e1-asbuilt.json").exists() and not f.get(db,"p4-electronics"):
        f.add(db,"p4-electronics","Supply computers to R1 and E1",66,"field",
              dict(observe="electronics",
                   reason="Verify plastic, boards and power before adding computer production. Protect E1 and route surplus to 2B06 and R1 ST-103."),
              ["p4-control"])
    r2 = root.parent/"r2/commission/r2-asbuilt.json"
    if r2.exists() and sum(s["objects"] for s in json.loads(r2.read_text())["stamps"]
                           if s["name"] in ("HUB-R2-Core","HUB-R2-Bridge")) == 328:
        db.execute("UPDATE jobs SET params=json_set(params,'$.reason',?) WHERE id='p4-electronics' AND state='waiting'",
                   ("R2 installed above E1. Verify sustained plastic and board supply, west bridge access and roof clearance. Protect E1 and restock 2B06.",))
        if not f.get(db,"p4-oil"):
            f.add(db,"p4-oil","O2 plastic and circuit board expansion",67,"field",
                  {"reason":"Survey the two unused oil nodes near (526, -89) and (494, -47). Check 240 crude/min, 160 plastic/min, residue disposal, power, copper sheets and delivery to all electronics lines."},
                  ["p4-south-g3"])
    if c1.exists() and json.loads(c1.read_text()).get("feed", {}).get("segments")==4:
        if not f.get(db,"p4-c2"):
            f.add(db,"p4-c2","C2 cable production above C1",68,"field",
                  dict(observe="c2",reason="Verify 60 cable per factory minute, copper sheet reserve and first HM-1 delivery. Walk the west stair before enclosing."))
        if not f.get(db,"p4-c1"):
            f.add(db,"p4-c1","C1 construction materials",68,"field",
                  {"reason":"Verify sustained dispatch and the E1 access bridge."},["p1-live"])
        db.execute("UPDATE jobs SET params=json_set(params,'$.observe','c1') WHERE id='p4-c1' AND state='waiting'")
    e1 = root.parent/"e1/commission/e1-asbuilt.json"
    if e1.exists() and sum(s["objects"] for s in json.loads(e1.read_text())["stamps"] if s["name"] in ("HUB-E1-Frame","HUB-E1-Startup")) == 610:
        if not f.get(db,"p4-ads-first"):
            f.add(db,"p4-ads-first","E1 first Assembly Director System in ST-106",75,
                  "ads-receipt",{},["p4-control","p4-south-g3"])
        db.execute("UPDATE jobs SET params=json_set(params,'$.observe','e1') WHERE id='p4-ads' AND state='waiting'")
        evidence=json.loads(e1.read_text())
        if (set(evidence.get('freight',{})) >= {'ST-101','ST-103','AS-101','ST-105','ST-107'} and
                evidence.get('north',{}).get('input')==5 and f.get(db,'p4-rods')['state']=='done'):
            f.magnet_observation(api)
            db.execute("UPDATE jobs SET params=json_insert(json_set(params,'$.observe','magnet'),"
                       "'$.north',json('true')) WHERE id='p4-mfg' AND state='waiting'")
    if (root/"commission/placed-Stair.json").exists():
        issue=json.loads((root/"commission/r1-asbuilt.json").read_text())
        if sum(s["objects"] for s in issue["stamps"])==1054:
            if not f.get(db,"p4-radio-first"):
                f.add(db,"p4-radio-first","R1 first radio control batch at ST-106",74,
                      "radio-receipt",{},["p4-south-g3","p4-control","p4-radio-kit"])
            note="R1 built and powered. Allow 151 MW. Verify sustained computer supply and 2 radio control units/min at ST-106 with P1 silica protected."
            db.execute("UPDATE jobs SET params=json_set(params,'$.reason',?,'$.observe','r1') WHERE id='p4-radio' AND state='waiting'",(note,))
    bind_nitrogen(db, root.parent/"n1/commission/as-built.json")
    bind_polymer(db, root.parent/"o2/commission/design/as-built.json")


def bind_polymer(db, report):
    """Switch the field order to measured production only after the isolation check."""
    if not report.exists() or not f.get(db,"p4-oil"):
        return
    receipt = json.loads(report.read_text())
    if not receipt.get("switched"):
        return
    f.need(receipt["crudeJoints"]==9 and receipt["fuelJoints"]==2 and len(receipt["net"])==16
           and "Build_GeneratorFuel_C_2146591345" in receipt["net"], "Check G4 start receipt")
    if not f.get(db,"o2-g4"):
        f.add(db,"o2-g4","O2 · Local fuel generation and isolated start",60,"field",{},["p4-south-g3"])
    for key, reason in [
        ("o2-g4","Verify sustained 60 plastic and 20 m³ fuel per minute, battery recovery and R2 dispatch on the isolated circuit."),
        ("p4-oil","Line A uses node 458. Survey node 459 for Line B. Size circuit boards, copper sheets, power and residue handling against actual demand.")]:
        db.execute("UPDATE jobs SET params=json_set(params,'$.reason',?) WHERE id=? AND state IN ('waiting','queued') AND kind='field'",(reason,key))
    db.execute("UPDATE jobs SET params=json_set(params,'$.observe','polymer') WHERE id='o2-g4' AND state IN ('waiting','queued') AND kind='field'")



def bind_nitrogen(db, report):
    """Separate the paid well from the remaining delivery and sustained R1 tests."""
    if not report.exists():
        return
    n = json.loads(report.read_text())
    order = f.get(db, "p4-nitrogen")
    if not order or order["state"] != "waiting":
        return
    first = f.get(db, "p4-radio-first")
    if not first or first["state"] != "done":
        return
    f.need(n["session"] == "test" and len(n["wires"]) == 6 and
           len(n["gas"]) == 2 and n["bill"]["Radio Control Unit"] == 10 and
           all(h["fill"] == 50 for h in n["gas"]), "Check the N1 well receipt")
    if json.loads(order["requires"]) == ["p4-advanced", "p4-radio"]:
        db.execute("UPDATE jobs SET requires=? WHERE id='p4-nitrogen' AND state='waiting'",
                   (json.dumps(["p4-advanced","p4-radio-first"]),))
        f.set_state(db,"p4-nitrogen","waiting","Well installed. Verify the N1 header, pipe and delivered flow to P1.")


if __name__=="__main__":
    db=f.open_db(f.HOME)
    with open(f.HOME/"queue.lock","a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        db.execute("begin immediate")
        try:
            bind(db,f.api_cache())
            db.commit()
        except Exception:
            db.rollback()
            raise
