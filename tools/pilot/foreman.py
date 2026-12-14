"""Single-writer construction queue. Remote construction requires an exact reviewed quote."""

import argparse
import contextlib
import fcntl
import hashlib
import json
import math
import os
import re
import sqlite3
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOME = Path(
    os.getenv("FOREMAN_STATE", Path.home() / ".local/share/satisfactory-pilot/jobs")
)
RUN = HERE.parent / "planner/runs/hm1-live"
SESSION = "test"
P1_ITEMS = {
    "Desc_ModularFrameHeavy_C": "Heavy Modular Frame",
    "Desc_ComputerSuper_C": "Supercomputer",
    "Desc_CircuitBoardHighSpeed_C": "AI Limiter",
    "Desc_Cement_C": "Concrete",
    "Desc_SteelPlate_C": "Steel Beam",
    "Desc_SteelPlateReinforced_C": "Encased Industrial Beam",
    "Desc_IronPlateReinforced_C": "Reinforced Iron Plate",
    "Desc_HighSpeedWire_C": "Quickwire",
    "Desc_QuartzCrystal_C": "Quartz Crystal",
    "Desc_SteelPipe_C": "Steel Pipe",
    "Desc_IronPlate_C": "Iron Plate",
    "Desc_ModularFrame_C": "Modular Frame",
    "Desc_CopperSheet_C": "Copper Sheet",
    "Desc_IronRod_C": "Iron Rod",
}


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def fetch(name):
    with urllib.request.urlopen("http://127.0.0.1:8080/" + name, timeout=8) as r:
        return json.load(r)


def digest(base):
    return hashlib.sha256(
        b"".join(Path(str(base) + ext).read_bytes() for ext in (".sbp", ".sbpcfg"))
    ).hexdigest()


def open_db(home):
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(home / "jobs.sqlite", isolation_level=None, timeout=6)
    db.row_factory = sqlite3.Row
    db.executescript("""
      CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY,title TEXT,rank INTEGER,requires TEXT,kind TEXT,
       params TEXT,state TEXT,note TEXT,changed INTEGER);
      CREATE TABLE IF NOT EXISTS events (job TEXT,state TEXT,note TEXT,at INTEGER);
      CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY,v TEXT);
      CREATE TRIGGER IF NOT EXISTS log_update AFTER UPDATE OF state,note ON jobs
        WHEN OLD.state!=NEW.state OR OLD.note!=NEW.note BEGIN
        INSERT INTO events VALUES(NEW.id,NEW.state,NEW.note,NEW.changed); END;
      CREATE UNIQUE INDEX IF NOT EXISTS singleton ON jobs((1)) WHERE state='running';
    """)
    return db


def add(db, key, title, priority, kind, params, requires=()):
    need(re.fullmatch("[a-z0-9][a-z0-9-]{0,53}", key), "invalid ID")
    need(
        title.strip() and len(title) <= 140 and 1 <= priority <= 999,
        "Invalid title or priority",
    )
    need(not get(db, key), "Job ID already in use")
    for dep in requires:
        need(
            get(db, dep) and get(db, dep)["state"] != "cancelled" and dep != key,
            "unknown dependency",
        )
    db.execute(
        "INSERT INTO jobs VALUES(?,?,?,?,?,?,'queued','',unixepoch())",
        (key, title, priority, json.dumps(requires), kind, json.dumps(params)),
    )
    db.execute("insert into events values(?, 'queued', ?, unixepoch())", (key, title))


def get(db, key):
    return db.execute("select * from jobs where id=?", (key,)).fetchone()


def set_state(db, key, state, note):
    db.execute(
        "UPDATE jobs SET state=?,note=?,changed=unixepoch() WHERE id=? AND (state<>? OR note<>?)",
        (state, note[:1800], key, state, note[:1800]),
    )


def summary(db):
    return [
        dict(r)
        for r in db.execute(
            "select id,title,rank,kind,state,note,changed,requires from jobs order by state='done',rank,rowid"
        )
    ]


def setting(db, k, v):
    db.execute("insert or replace into settings values(?,?)", (k, str(v)))


def board(db):
    settings = dict(db.execute("select key,v from settings"))
    last = int(settings.get("heartbeat", 0))
    jobs = summary(db)
    completed = {j["id"] for j in jobs if j["state"] == "done"}
    for row in jobs:
        if row["state"] in ("queued", "waiting"):
            needs = [d for d in json.loads(row["requires"]) if d not in completed]
            if needs:
                row.update(state="waiting", note="Needs " + ", ".join(needs))
            elif row["kind"] == "field":
                params = json.loads(get(db, row["id"])["params"])
                if (params.get("observe") or params.get("w1")) and row["note"] and not row["note"].startswith("Needs "):
                    continue
                row.update(
                    state="waiting",
                    note=field_status(params),
                )
    return {
        "paused": settings.get("paused") == "1",
        "heartbeat": last,
        "worker": settings.get("worker", "starting")
        if 0 <= time.time() - last < 100
        else "worker overdue",
        "jobs": jobs,
    }


def manage(db, op, args):
    if op == "add":
        key, title, rank, kind, value, *deps = args
        need(kind in ("field", "stock", "rate"), "Use field, stock or rate")
        if kind == "field":
            need(5 <= len(value.strip()) <= 240, "Describe what to verify")
            params = {"reason": value}
        else:
            params = json.loads(value)
            need(
                isinstance(params, dict)
                and 0 < len(params) <= 24
                and all(
                    k.strip()
                    and not k.startswith("_")
                    and type(v) in (int, float)
                    and math.isfinite(v)
                    and v > 0
                    for k, v in params.items()
                ),
                "Expected positive item targets",
            )
        return add(db, key, title, int(rank), kind, params, deps)
    if op in ("pause", "resume"):
        setting(db, "paused", int(op == "pause"))
        reset_samples(db)
        return
    key, value = args
    job = get(db, key)
    need(
        job and job["state"] in ("queued", "waiting", "review"), "Job cannot be changed"
    )
    if op == "priority":
        rank = int(value)
        need(1 <= rank <= 999, "Priority must be 1 to 999")
        db.execute("update jobs set rank=?,changed=unixepoch() where id=?", (rank, key))
        db.execute(
            "insert into events values(?,?,?,unixepoch())",
            (key, job["state"], "Priority " + str(rank)),
        )
        return
    need(
        len(value.strip()) >= 20,
        "Provide a receipt or reason of at least 20 characters",
    )
    if op == "progress":
        need(job["kind"] == "field" and job["state"] in ("queued", "waiting")
             and len(value) <= 400, "Use a short progress note for an open field job")
        params = json.loads(job["params"])
        params["progress"] = value.strip()
        db.execute("update jobs set params=?, changed=unixepoch() where id=?", (json.dumps(params),key))
        db.execute("insert into events values(?,?,?,unixepoch())", (key,job["state"],value.strip()))
        return
    if op == "cancel":
        need(
            job["state"] != "review", "Review interrupted placements before cancelling"
        )
        need(
            not any(
                key in json.loads(j["requires"]) and j["state"] != "cancelled"
                for j in summary(db)
            ),
            "Active jobs still depend on this job",
        )
        return set_state(db, key, "cancelled", value)
    if op == "resolve":
        need(
            job["state"] == "review" and job["kind"] == "stamp",
            "Expected an interrupted stamp",
        )
        need(
            value.startswith(("built ", "absent ")),
            "Use built or absent followed by inspection evidence",
        )
        return set_state(
            db, key, "done" if value.startswith("built ") else "cancelled", value
        )
    need(
        op == "verify"
        and job["kind"] == "field"
        and job["state"] in ("queued", "waiting"),
        "Field receipt required",
    )
    need(
        all(get(db, d)["state"] == "done" for d in json.loads(job["requires"])),
        "Dependencies incomplete",
    )
    set_state(db, key, "done", value)


def reset_samples(db):
    db.execute("""update jobs set params=json_remove(params,'$._since','$._last')
                where kind in ('rate','generation') and state!='done' and json_valid(params)""")


def bind(db):
    db.execute("INSERT OR IGNORE INTO settings VALUES ('paused','0')")
    for key, title, rank, kind, params, deps in [
        ("hm1", "HM-1 warehouse and automatic sorting", 1, "warehouse", {}, []),
        (
            "p1-supply",
            "Survey the bauxite buffer and P1 grid",
            2,
            "survey",
            {},
            ["hm1"],
        ),
        (
            "l2-kit",
            "Stage steel and concrete in HM-1 for the rail approach",
            3,
            "stock",
            {"Steel Pipe": 120, "Steel Beam": 120, "Concrete": 350},
            ["hm1"],
        ),
        (
            "f1x",
            "Increase concrete supply at Hamburg",
            10,
            "rate",
            {"Concrete": 55},
            ["hm1"],
        ),
        (
            "l2-main",
            "L2 main line and paired stations to the P1 yard",
            50,
            "field",
            {"reason": "Track, freight platforms and a loaded train trial required"},
            ["l2-kit"],
        ),
        (
            "p1-grid",
            "Secure the 171 MW plant supply",
            60,
            "field",
            {"reason": "Check local grid and generation under load"},
            ["p1-supply"],
        ),
        (
            "p1-live",
            "Commission the first aluminum works",
            90,
            "rate",
            {"Alclad Aluminum Sheet": 29, "Aluminum Casing": 59},
            ["p1-grid", "l2-main"],
        ),
        (
            "l2-region",
            "Regional extensions beyond the first production line",
            100,
            "field",
            {"reason": "Survey the remaining regional corridors"},
            ["p1-live"],
        ),
    ]:
        if not get(db, key):
            add(db, key, title, rank, kind, params, deps)
    # These IDs describe the installed Hamburg expansion in the test save.
    # Only activate the commissioning gates once we have placement receipts.
    if all(
        get(db, key) and get(db, key)["state"] == "done"
        for key in ("p1-generation", "service-walk", "l2-south", "l2-piers")
    ):
        bind_site(db)


def bind_site(db):
    field = lambda text: {"reason": text}
    south = {
        "ids": ["Build_GeneratorFuel_C_2147149146", "Build_GeneratorFuel_C_2147149145"],
        "circuit": 3,
        "mw": 500,
        "spare": 300,
    }
    bill = RUN.parent / "l2-live" / "issued.json"
    if bill.exists():
        cost = json.loads(bill.read_text())["HUB-P1-Works"]["cost"]
        need(
            cost and all(v > 0 and k.startswith("Desc_") for k, v in cost.items()),
            "Invalid P1 issue",
        )
        kit = get(db, "p1-kit")
        if not kit:
            add(
                db,
                "p1-kit",
                "Stage materials for the P1 process block",
                12,
                "kit",
                cost,
                ["hm1"],
            )
        elif json.loads(kit["params"]) != cost:
            need(
                kit["state"] in ("queued", "waiting"),
                "Inspect prior P1 issue before restaging",
            )
            db.execute(
                "update jobs set params=? where id='p1-kit'", (json.dumps(cost),)
            )
            set_state(db, "p1-kit", "waiting", "Revised P1 issue, stock check pending")
    for key, title, rank, kind, params, deps in [
        (
            "access-clear",
            "Clear the stair beam and test the oil service walkway",
            5,
            "field",
            field("Confirm both landings and a supported walk on the corrected stair"),
            ["service-walk"],
        ),
        (
            "south-flow",
            "Connect the crude branch and prove 500 MW available",
            6,
            "generation",
            south,
            ["p1-generation"],
        ),
        (
            "l2-trial",
            "Run the first loaded HM-1 to P1 round trip",
            22,
            "field",
            field(
                "Verify both stations, train stops and cargo received in each direction"
            ),
            ["l2-south", "l2-piers", "south-flow"],
        ),
        (
            "p1-core",
            "Build P1 foundations and production hall",
            62,
            "field",
            field(
                "Check materials, support elevations, factory footprint and machine receipts"
            ),
            ["l2-main", "p1-grid"],
        ),
        (
            "p1-feeder",
            "Connect the rail station to the aluminum plant",
            64,
            "field",
            field("Check station bypass, BK-GRID continuity and 171 MW headroom with freight running"),
            ["p1-core", "p1-grid"],
        ),
        (
            "p1-inputs",
            "Connect ore, coal, quartz, copper and water",
            65,
            "field",
            field("Check actual rates, water return flow and finished goods route"),
            ["p1-core"],
        ),
    ]:
        if not get(db, key):
            add(db, key, title, rank, kind, params, deps)
    supplies = [
        ("p1-water", "Prime the P1 water main", "Verify power to WX-101 and both pumps, connected main and water arriving in the refinery"),
        ("p1-bauxite", "Supply 120 bauxite/min from BX", "Verify the existing miner, ore route, power and delivery to the P1 refinery"),
        ("p1-coal", "Supply 60 coal/min to the scrap refinery", "Verify extraction, power and conveyor throughput at the machine"),
        ("p1-quartz", "Supply 60 raw quartz/min for silica", "Verify extraction, power and delivery to the silica constructors"),
        ("p1-freight", "Automate P1 copper and return freight", "Prove 10 copper ingots/min inbound and return sheets and casings to HM-1 without inventory transfers"),
    ]
    edges = [
        ("p1-grid", "south-flow"),
        ("l2-main", "l2-trial"),
        ("p1-live", "p1-inputs"),
        ("p1-live", "p1-feeder"),
    ]
    if get(db, "p1-inputs")["state"] in ("queued", "waiting"):
        for rank,(key,title,reason) in enumerate(supplies, start=65):
            if not get(db, key):
                add(db, key, title, rank, "field", field(reason), ["p1-feeder"])
            edges.append(("p1-inputs", key))
    if get(db, "p1-kit"):
        edges.append(("p1-core", "p1-kit"))
    for key, extra in edges:
        job = get(db, key)
        deps = json.loads(job["requires"])
        if job["state"] in ("queued", "waiting") and extra not in deps:
            db.execute(
                "update jobs set requires=? where id=?",
                (json.dumps(deps + [extra]), key),
            )
            set_state(
                db,
                key,
                "waiting",
                "Needs "
                + ", ".join(d for d in deps + [extra] if get(db, d)["state"] != "done"),
            )


def api_cache():
    cache = {}

    def api(name):
        if name not in cache:
            cache[name] = fetch(name)
        return cache[name]

    return api


def stability_watch(db):
    if not get(db, "p0-stability"):
        add(db, "p0-stability", "Check power and material gaps before expansion", 12, "field",
            {"observe":"stability", "reason":"Review sustained deficits and overnight uptime. Keep independent Phase 4 work moving."})


def stability_observation(api):
    grids = api("getPower")
    need(bool(grids), "No circuits reported")
    def margin(g):
        live = g["PowerCapacity"] - g["PowerConsumed"]
        peak = g["PowerCapacity"] - g["PowerMaxConsumed"]
        fault = " TRIPPED" if g["FuseTriggered"] else ""
        return f"C{g['CircuitGroupID']}{fault} {live:+.0f}/{peak:+.0f}"
    items = {r["Name"]:r for r in api("getProdStats")}
    def net(name):
        if name not in items:
            return name+" unknown"
        row = items[name]
        return f"{name} {row['CurrentProd']-row['CurrentConsumed']:+.1f}"
    return ("MW now/peak · " + " · ".join(map(margin, grids)) +
            " · net/min · " + " · ".join(map(net, ["Screws","Steel Pipe","Water","Crude Oil","Automated Wiring"])))


def field_status(p):
    return (p["progress"] + " · " if p.get("progress") else "") + p["reason"]


def radio_observation(api):
    """Read current stock independently of nameplate rates. Keep acceptance manual."""
    machines = {m["ID"]: m for m in api("getFactory")}
    stages = []
    for actor, recipe in (
        ("Build_ConstructorMk1_C_2146645853", "Quartz Crystal"),
        ("Build_ManufacturerMk1_C_2146645765", "Crystal Oscillator"),
        ("Build_ManufacturerMk1_C_2146645683", "Radio Control Unit"),
    ):
        m = machines.get(actor)
        need(m and m["Recipe"] == recipe, "Inspect R1 recipe or replacement")
        power = m["PowerInfo"]
        need(power["CircuitID"] == 3 and not power["FuseTriggered"], "Check R1 feeder")
        stages.append(m)
    receipt, = [s for s in api("getStorageInv") if s["ID"] == "Build_StorageContainerMk2_C_2146645565"]
    stock = receipt["Inventory"]
    need(all(i["Name"] == "Radio Control Unit" for i in stock), "Check ST-106 contents")
    n = sum(i["Amount"] for i in stock)
    rates = [m["production"][0]["CurrentProd"] for m in stages]
    received = n >= 2 and all(math.isfinite(rate) and rate > 0 for rate in rates)
    current = f"ST-106 {n} RCU · {rates[2]:.2f}/2 per factory min"
    if n >= 250:
        return received, current + " · 250-unit lot in dispatch"
    for m in stages:
        if m["IsProducing"]:
            continue
        inputs = {i["Name"]: i["Amount"] for i in m["InputInventory"]}
        for item in m["ingredients"]:
            held = inputs.get(item["Name"], 0)
            if held < item["Amount"]:
                return received, current + f" · {item['Name']} {held}/{item['Amount']}"
    return received, current + " · " + ("all running" if all(m["IsProducing"] for m in stages) else "check output")


def construction_observation(api):
    """Report production and bin counts separately. A snapshot cannot prove sustained dispatch."""
    machines = {m["ID"]: m for m in api("getFactory")}
    bins = {b["ID"]: b for b in api("getStorageInv")}
    def rate(actor, recipe):
        m = machines.get("Build_" + actor)
        need(m and m["Recipe"] == recipe, "Check C1 machine and recipe")
        power = m["PowerInfo"]
        need(power["CircuitID"] == 3 and not power["FuseTriggered"], "Check C1 power")
        n = m["production"][0]["CurrentProd"]
        need(math.isfinite(n) and n >= 0, "Check C1 telemetry")
        return n
    def stock(suffix, item):
        b = bins.get("Build_StorageContainerMk2_C_214650" + suffix)
        need(b and all(i["Name"] == item for i in b["Inventory"]), "Check C1 dispatch stock")
        return sum(i["Amount"] for i in b["Inventory"])
    concrete = sum(rate(f"ConstructorMk1_C_214650193{i}", "Concrete") for i in (2, 3, 4))
    plates = rate("AssemblerMk1_C_2146501867", "Reinforced Iron Plate")
    return (f"C1 machine rates per factory min · concrete {concrete:.1f}/40 · reinforced plates {plates:.2f}/3"
            f" · ST-104 {stock('1830', 'Concrete')} · ST-105 {stock('1829', 'Reinforced Iron Plate')}")


def sheet_observation(api):
    """Read independent extractor, conversion and warehouse measurements."""
    machines = {r["ID"]: r for fn in ("getFactory", "getExtractor") for r in api(fn)}
    bins = {r["ID"]: r["Inventory"] for r in api("getStorageInv")}

    def rate(kind, number, item):
        m = machines.get(f"Build_{kind}_C_{number}")
        need(m and m["Recipe"] == item, "Check C5 machine or recipe")
        power = m["PowerInfo"]
        need(power["CircuitID"] == 3 and not power["FuseTriggered"], "Check C5 feeder")
        output, = [r for r in m["production"] if r["Name"] == item]
        n = output["CurrentProd"]
        need(math.isfinite(n) and n >= 0, "Check C5 rate")
        return n

    def held(number):
        stock = bins.get(f"Build_StorageContainerMk2_C_{number}")
        need(stock is not None and all(v["Name"] == "Copper Sheet" for v in stock), "Check sheet dock")
        return sum(v["Amount"] for v in stock)

    ore = rate("MinerMk1", 2147407095, "Copper Ore")
    ingots = sum(rate("SmelterMk1", n, "Copper Ingot") for n in range(2147380080, 2147380084))
    constructors = [2147380307, 2147380306, 2147380305, 2147380201, 2147380200, 2147380199]
    sheets = sum(rate("ConstructorMk1", n, "Copper Sheet") for n in constructors)
    return (f"C5 per factory min · ore {ore:.1f}/120 · ingots {ingots:.1f}/120 · sheets {sheets:.1f}/60"
            f" · dispatch {held(2147379979)} · HM-1 supply bin {held(2147267493)}")


def eastern_observation(api):
    """C3 and the legacy consumer can run independently. Do not infer a delivery."""
    machines = {m["ID"]: m for m in api("getFactory")}

    def rate(actor, recipe):
        m = machines.get("Build_" + actor)
        need(m and m["Recipe"] == recipe, "Check C3 route and recipe")
        power = m["PowerInfo"]
        need(power["CircuitID"] == 3 and not power["FuseTriggered"], "Check C3 route power")
        n = m["production"][0]["CurrentProd"]
        need(math.isfinite(n) and n >= 0, "Check C3 telemetry")
        return n

    frames = sum(rate(f"AssemblerMk1_C_214711{i}", "Modular Frame") for i in (2871, 2771))
    plates = sum(rate(f"AssemblerMk1_C_214711{i}", "Reinforced Iron Plate") for i in (2873, 2872))
    heavy = rate("ManufacturerMk1_C_2146929165", "Heavy Modular Frame")
    dock = next((b for b in api("getStorageInv")
                 if b["ID"] == "Build_StorageContainerMk2_C_2147112479"), None)
    need(dock and all(i["Name"] == "Modular Frame" for i in dock["Inventory"]), "Check C3 dispatch stock")
    stock = sum(i["Amount"] for i in dock["Inventory"])
    return (f"C3 per factory min · reinforced plates {plates:.2f}/6 · frames {frames:.2f}/4"
            f" · ST-102 holds {stock} · legacy heavy frames {heavy:.2f}/2")


def polymer_observation(api):
    """Report actual Line A rates and storage without certifying steady duty."""
    plant = {v["ID"]: v for v in api("getFactory")}
    def rate(number, name):
        machine = plant[f"Build_OilRefinery_C_{number}"]
        need(machine["Recipe"] in ("Plastic", "Residual Fuel"), "Check O2 recipe")
        out, = [v for v in machine["production"] if v["Name"] == name]
        return out["CurrentProd"]
    plastic = sum(rate(n, "Plastic") for n in (2147191968,2147191967,2147191943,2147191942))
    fuel = rate(2147191941, "Fuel")
    gen, = [v for v in api("getGenerators") if v["ID"] == "Build_GeneratorFuel_C_2146591345"]
    grid, = [v for v in api("getPower") if gen["PowerInfo"]["CircuitID"] in v["AssociatedCircuits"]]
    need(len(grid["AssociatedCircuits"]) == 1 and grid["BatteryCapacity"] == 100, "Check B1 isolation")
    state = "TRIPPED" if grid["FuseTriggered"] else f'{grid["PowerProduction"]:.0f} MW'
    targets = ("80", "26.67") if gen.get("PowerShards", 0) >= 1 else ("60", "20")
    return (f'O2 {plastic:.1f}/{targets[0]} plastic · {fuel:.2f}/{targets[1]} m³ fuel per min · '
            f'G4 {state} · load {grid["PowerConsumed"]:.0f} MW · B1 {grid["BatteryPercent"]:.1f}/100 MWh')


def electronics_observation(api):
    """Gross rates for E1 and R1 with the installed electronics recipes."""
    machines = api("getFactory")
    tier9 = phase5_active(api)
    paid = tier9 or delivery_status(api, "p4-ads")[0]
    rates = {"Radio Control Unit": 2.0}
    if not paid:
        rates["Assembly Director System"] = 0.5
    for name in ("Assembly Director System", "Radio Control Unit", "Adaptive Control Unit",
                 "Supercomputer", "High-Speed Connector", "Computer", "Circuit Board"):
        if paid and name not in rates:
            continue
        rows = [m for m in machines if m.get("Recipe") == name]
        need(bool(rows) and rates.get(name, 0) > 0, "Check electronics recipe for " + name)
        def amounts(machine):
            out = machine["production"][0]
            need(out["Name"] == name and out["Amount"] > 0, "Check electronics product")
            return {i["Name"]: i["Amount"] / out["Amount"] for i in machine["ingredients"]}
        bill = amounts(rows[0])
        need(all(amounts(m) == bill for m in rows), "Check mixed electronics recipes")
        for item, qty in bill.items():
            need(math.isfinite(qty) and qty > 0, "Check ingredient amount")
            rates[item] = rates.get(item, 0) + qty * rates[name]
    def report(item):
        actual = sum(p["CurrentProd"] for m in machines for p in m.get("production", [])
                     if p.get("Name") == item)
        need(math.isfinite(actual) and actual >= 0, "Check electronics telemetry")
        return f"{item} {actual:.2f}/{rates[item]:g}"
    target = "E1 paid · R1 2" if paid else "E1 0.5 + R1 2"
    if tier9:
        target = "Tier 9 research · R1 2"
    return target + " · factory output/order demand per min · " + " · ".join(
        report(item) for item in ("Computer", "Circuit Board", "Plastic"))


def cable_observation(api):
    machines = {m["ID"]: m for m in api("getFactory")}
    bins = {b["ID"]: b for b in api("getStorageInv")}
    def rate(ids, recipe):
        total = 0
        for suffix in ids:
            m = machines.get(f"Build_ConstructorMk1_C_214642{suffix}")
            need(m and m["Recipe"] == recipe, "Check C2 machine and recipe")
            p = m["PowerInfo"]
            need(p["CircuitID"] == 3 and p["FuseTriggered"] is False, "Check C2 feeder")
            n = m["production"][0]["CurrentProd"]
            need(math.isfinite(n) and n >= 0, "Check C2 production rate")
            total += n
        return total
    def quantity(suffix, name):
        b = bins.get(f"Build_StorageContainerMk2_C_{suffix}")
        need(b and all(i["Name"] == name for i in b["Inventory"]), "Check C2 bin or bay")
        return sum(i["Amount"] for i in b["Inventory"])
    wire = rate([3602, 3601, 3600, 3546], "Wire")
    cable = rate([3545, 3544], "Cable")
    copper = quantity(2146423506, "Copper Ingot")
    ready = quantity(2146423505, "Cable")
    stock = sum(quantity(s, "Cable") for s in (2147267654, 2147267655))
    return (f"C2 per factory min · wire {wire:.1f}/120 · cable {cable:.1f}/60"
            f" · ST-101 {copper} copper · ST-102 {ready} cable · HM-1 bay 1B01 {stock}")


def ads_observation(api):
    """Keep belt receipt and phase delivery independent."""
    machine, = [m for m in api("getFactory") if m["ID"] == "Build_AssemblerMk1_C_2146587530"]
    power = machine["PowerInfo"]
    need(machine["Recipe"] == "Assembly Director System", "Check E1 AS-103 recipe")
    need(power["CircuitID"] == 3 and power["FuseTriggered"] is False, "Check E1 feeder")
    dest, = [s for s in api("getStorageInv") if s["ID"] == "Build_StorageContainerMk2_C_2146587386"]
    code = "Desc_SpaceElevatorPart_7_C"
    need(all(i["ClassName"] == code for i in dest["Inventory"]), "Check E1 ST-106 contents")
    n = sum(i["Amount"] for i in dest["Inventory"])
    elevator, = api("getSpaceElevator")
    part, = [r for r in elevator["CurrentPhase"] if r["ClassName"] == code]
    need(part["TotalCost"] == 500 and 0 <= part["RemainingCost"] <= 500, "Check elevator phase")
    rate = machine["production"][0]["CurrentProd"]
    need(math.isfinite(rate) and rate >= 0, "Check AS-103 telemetry")
    active = "running" if machine["IsProducing"] else "idle"
    status = (f"E1 AS-103 {active} · {rate:.2f}/0.5 per factory min · "
              f"ST-106 {n} ADS · elevator {500-part['RemainingCost']}/500")
    return n >= 1 and rate > 0, status


def magnet_observation(api):
    machines = {m["ID"]: m for m in api("getFactory")}
    status = []
    for suffix, recipe, target in (("7643", "Electromagnetic Control Rod", "Rods"),
                                   ("7642", "Magnetic Field Generator", "Generators")):
        m = machines["Build_AssemblerMk1_C_214658" + suffix]
        need(m["Recipe"] == recipe, "Check E1 recipe for " + recipe)
        power = m["PowerInfo"]
        need(power["CircuitID"] == 3 and power["FuseTriggered"] is False, "Check E1 feeder")
        rate = m["production"][0]["CurrentProd"]
        need(math.isfinite(rate) and rate >= 0, "Check E1 production rate")
        status.append(f"{target} {rate:.2f}/0.5 per factory min")
    code = "Desc_SpaceElevatorPart_6_C"
    output, = [b for b in api("getStorageInv") if b["ID"] == "Build_StorageContainerMk2_C_2146587385"]
    need(all(i["ClassName"] == code for i in output["Inventory"]), "Check E1 ST-107 contents")
    inventory = sum(i["Amount"] for i in output["Inventory"])
    phase, = api("getSpaceElevator")
    part, = [p for p in phase["CurrentPhase"] if p["ClassName"] == code]
    need(part["TotalCost"] == 500 and 0 <= part["RemainingCost"] <= 500, "Check generator ledger")
    status.append(f"ST-107 {inventory} MFG · elevator {500-part['RemainingCost']}/500")
    return " · ".join(status)


NORTH_LINES = {
    "turbo": ("2147442669", "2147442579", "Turbo Motor", 0.6, 50),
    "cooling": ("2145915192", "2145915062", "Cooling System", 3.0, 400),
    "fusion": ("2146934711", "2146934603", "Fused Modular Frame", 1, 100),
}


def north_line(api, line):
    machine, dock, product, design, lot = NORTH_LINES[line]
    prefix = "Build_ManufacturerMk1_C_" if line == "turbo" else "Build_Blender_C_"
    m, = [r for r in api("getFactory") if r["ID"] == prefix + machine]
    need(m["Recipe"] == product and m["PowerInfo"]["CircuitID"] == 3 and
         not m["PowerInfo"]["FuseTriggered"], "Inspect north line recipe or feeder")
    output, = [r for r in m["production"] if r["Name"] == product]
    rate = output["CurrentProd"]
    need(math.isfinite(rate) and rate >= 0, "Check production rate")
    bin_row, = [r for r in api("getStorageInv") if r["ID"] == "Build_StorageContainerMk2_C_" + dock]
    need(all(v["Name"] == product for v in bin_row["Inventory"]), "Check north line dispatch dock")
    n = sum(v["Amount"] for v in bin_row["Inventory"])
    held = {v["Name"]:v["Amount"] for v in m["InputInventory"]}
    low = [v["Name"] for v in m["ingredients"] if held.get(v["Name"], 0) < v["Amount"]]
    state = "running" if m["IsProducing"] else ("low " + ", ".join(low) if low else "check cycle")
    return f"{product} · {rate:.2f}/{design:g} per factory min · {state} · dock {n} · first allocation {lot}"


def check(kind, p, api):
    if kind == "ads-receipt":
        received, status = ads_observation(api)
        return received, status + " · First receipt only"
    if kind == "radio-receipt":
        received, status = radio_observation(api)
        return received, status + " · First batch only"
    if kind == "field":
        if p.get("observe") in NORTH_LINES:
            return False, north_line(api, p["observe"]) + " · " + field_status(p)
        if p.get("observe") == "stability":
            return False, stability_observation(api) + " · " + field_status(p)
        if p.get("observe") == "magnet":
            return False, magnet_observation(api) + " · " + field_status(p)
        if p.get("observe") == "polymer":
            return False, polymer_observation(api) + " · " + field_status(p)
        if p.get("observe") == "electronics":
            return False, electronics_observation(api) + " · " + field_status(p)
        if p.get("observe") == "c1":
            return False, construction_observation(api) + " · " + field_status(p)
        if p.get("observe") == "c5":
            return False, sheet_observation(api) + " · " + field_status(p)
        if p.get("observe") == "c3":
            return False, eastern_observation(api) + " · " + field_status(p)
        if p.get("observe") == "c2":
            return False, cable_observation(api) + " · " + field_status(p)
        if p.get("observe") == "e1":
            return False, ads_observation(api)[1] + " · " + field_status(p)
        if p.get("observe") == "r1":
            return False, radio_observation(api)[1] + " · " + field_status(p)
        return False, field_status(p)
    if kind == "milestone":
        rows = [s for s in api("getSchematics") if s["ID"] == p["id"]]
        need(len(rows) == 1, "Check milestone identity")
        target = rows[0]
        if target["Purchased"] is not True:
            return False, "HUB payment pending · " + ", ".join(
                f"{i['Name']} {i['RemainingCost']}" for i in target["Cost"]
                if i["RemainingCost"] > 0
            )
        expected = set(p["recipes"])
        need(expected and expected <= {r["ID"] for r in target["Recipes"]},
             "Check milestone recipe list")
        unlocked = {r["ID"] for r in api("getRecipes") if r["Unlocked"] is True}
        if expected - unlocked:
            return False, "Unlock pending · " + ", ".join(sorted(expected - unlocked))
        return True, target["Name"] + " purchased · " + ", ".join(sorted(expected))
    if kind == "generation":
        generators = {v["ID"]: v for v in api("getGenerators")}
        grid = next(
            (g for g in api("getPower") if p["circuit"] in g["AssociatedCircuits"]),
            None,
        )
        if not grid or grid["FuseTriggered"]:
            return False, "Utility feeder unavailable"
        margin = grid["PowerCapacity"] - grid["PowerConsumed"]
        output = sum(
            generators.get(n, {}).get("DynamicProdCapacity", 0) for n in p["ids"]
        )
        return (
            output >= p["mw"] and margin >= p["spare"],
            f"South generators {output:.0f}/{p['mw']} MW available, feeder spare {margin:.0f}/{p['spare']} MW",
        )
    if kind == "survey":
        buf = next(v for v in api("getStorageInv") if v["ID"].endswith("_2146664937"))
        amt = sum(i["Amount"] for i in buf["Inventory"] if i["Name"] == "Bauxite")
        pole = next(v for v in api("getPowerPoles") if v["ID"].endswith("_2146743253"))
        grid = next(
            g for g in api("getPower") if pole["CircuitID"] in g["AssociatedCircuits"]
        )
        return (
            True,
            f"Bauxite {amt}. Tie-in on circuit {pole['CircuitID']}, {grid['PowerCapacity']} MW total, plant needs 171 MW with margin.",
        )
    if kind == "rate":
        p = {k: v for k, v in p.items() if not k.startswith("_")}
        values = {i["Name"]: i["CurrentProd"] for i in api("getProdStats")}
        return all(values.get(k, 0) >= v for k, v in p.items()), ", ".join(
            f"{k} {int(values.get(k, 0))}/{v} per min" for k, v in p.items()
        )
    if kind in ("warehouse", "stock", "kit"):
        cfg = json.loads((RUN / "warehouse.json").read_text())
        items = {b["ID"]: b for b in api("getStorageInv")}
        stock = {}
        by_class = {}
        seen = set()
        # L2 is physical freight. Observe its sorted bins without giving
        # the stack collector a second source for the same materials.
        lines = list(cfg["lines"])
        signs = RUN / "displays/displays.json"
        if signs.exists():
            board = json.loads(signs.read_text())
            need(board["session"] == SESSION, "Check warehouse display session")
            for bay in board["bays"]:
                if bay.get("source") == "L2":
                    need(len(bay["bins"]) == 2, "Check L2 receiving bins")
                    lines.append({"item": bay["code"], "bins": bay["bins"]})
        for line in lines:
            for name in line["bins"]:
                need(name not in seen, "Duplicate supply bin")
                seen.add(name)
                for i in items[name]["Inventory"]:
                    need(i["ClassName"] == line["item"], "Mis-sorted warehouse bin")
                    stock[i["Name"]] = stock.get(i["Name"], 0) + i["Amount"]
                    by_class[line["item"]] = by_class.get(line["item"], 0) + i["Amount"]
        if kind == "kit":
            players = [a for a in api("getPlayer") if a["Online"] and not a["Dead"]]
            if len(players) != 1:
                return False, "Need one active Pioneer"
            for i in players[0]["Inventory"]:
                k = i.get("ClassName")
                if k in p:
                    by_class[k] = by_class.get(k, 0) + i["Amount"]
            missing = sorted(
                (
                    (n - by_class.get(k, 0), P1_ITEMS.get(k, k[5:-2]))
                    for k, n in p.items()
                    if n > by_class.get(k, 0)
                ),
                reverse=True,
            )
            detail = ", ".join(f"{n} {k}" for n, k in missing)
            return not missing, "HM-1 + backpack · " + (
                "missing " + detail
                if missing
                else "all " + str(len(p)) + " items staged"
            )
        if kind == "stock":
            return all(stock.get(k, 0) >= v for k, v in p.items()), ", ".join(
                f"{k} {stock.get(k, 0)}/{v}" for k, v in p.items()
            )
        rows = [
            json.loads(line) for line in (RUN / "tests.jsonl").read_text().splitlines()
        ]
        count = 46 if (RUN / "issued/tier8-inlets.json").is_file() else 42
        need(
            len(rows) > 1
            and not rows[-1]["errors"]
            and rows[-1]["bins"] == 48
            and rows[-1]["filters"] == count,
            "Commissioning check missing",
        )
        delivered = [k for k, n in stock.items() if n > rows[0]["stock"].get(k, 0)]
        return (
            len(delivered) >= 3 and len(stock) >= 6,
            f"48 bins, {count} filters, receipts in {len(delivered)} materials since first inspection",
        )
    raise ValueError("Unknown check")


def deploy(db, job, p, api):
    import actions

    name = p["name"]
    need(time.time() < p["expires"], "Placement authorization expired")
    need(digest(p["base"]) == p["sha"], "Installed blueprint changed")
    profile = next(v for v in api("getBlueprints") if v["Name"] == name)
    cost = {r["ClassName"]: r["Amount"] for r in profile["BlueprintCost"]}
    need(cost and cost == p["cost"] and min(cost.values()) > 0, "Native cost changed")
    need(not any(g["FuseTriggered"] for g in api("getPower")), "Power fault")
    with actions.bridge() as client, contextlib.ExitStack() as stack:
        for var, value in (
            (actions.client_scope, client),
            (actions.epoch_scope, p["epoch"]),
        ):
            stack.callback(var.reset, var.set(value))
        st = actions.status()
        need(
            st["session"] == SESSION
            and st["mode"] == "foot"
            and not st["on_ladder"]
            and st["speed_cm_s"] < 5
            and not st["paused"],
            "Pioneer busy",
        )

        def wh(op, **kw):
            return actions.call("warehouse", session=SESSION, op=op, **kw)

        x, y, z, yaw = p["pose"]

        def proxies():
            return wh(
                "survey",
                **{"class": "FGBlueprintProxy"},
                x=x * 100,
                y=y * 100,
                z=z * 100,
                radius=5,
            )["rows"]

        need(not proxies(), "Anchor occupied. Inspect before resubmitting")
        before = wh("bag")["items"]
        need(
            all(before.get(k, 0) >= v for k, v in cost.items()),
            "Build kit no longer in backpack",
        )
        need(not wh("holo")["equipped"], "Build gun already busy")

        def preview():
            time.sleep(0.55)
            r = wh("holo")
            need(
                r.get("name") == name and r.get("unlocked"),
                "Preview unavailable or locked",
            )
            return r

        wh("select", name=name)
        try:
            h = preview()

            def align(**kwargs):
                wh("align", actor=h["type"], name=name, **kwargs)
                return preview()

            if h["locked"]:
                h = align(lock=False)
            for _ in range(3):
                d = (yaw - h["yaw"] + 180) % 360 - 180
                if abs(d) < 0.01:
                    break
                h = align(scroll=round(d / 10))
            need(abs((yaw - h["yaw"] + 180) % 360 - 180) < 0.01, "Incorrect rotation")
            if not h["locked"]:
                h = align(lock=True)
            h = align(
                dx=x * 100 - h["anchor"]["x"],
                dy=y * 100 - h["anchor"]["y"],
                dz=z * 100 - h["anchor"]["z"],
            )
            need(
                h["locked"]
                and h["ok"]
                and math.dist([h["loc"][k] for k in "xyz"], [x * 100, y * 100, z * 100])
                < 1,
                "Preview rejected " + str(h.get("reasons")),
            )
            now = actions.status()
            need(
                math.dist(
                    list(now["position_cm"].values()), list(st["position_cm"].values())
                )
                < 10
                and abs(now["yaw"] - st["yaw"]) < 2
                and abs(now["pitch"] - st["pitch"]) < 2,
                "Manual takeover",
            )
            need(
                not proxies() and time.time() < p["expires"],
                "Placement no longer eligible",
            )
            set_state(
                db, job["id"], "running", "Dispatch recorded. No automatic retry."
            )
            wh(
                "stamp",
                name=name,
                actor=h["type"],
                x=x * 100,
                y=y * 100,
                z=z * 100,
                yaw=yaw,
                commit=True,
                cost=cost,
            )
            time.sleep(2)
            after = wh("bag")["items"]
            delta = {
                k: v - after.get(k, 0)
                for k, v in before.items()
                if after.get(k, 0) != v
            }
            proof = proxies()
            need(
                delta == cost and len(proof) == 1,
                "Inspect placement and inventory before proceeding",
            )
            return True, json.dumps(
                {
                    "stamp": name,
                    "pose": p["pose"],
                    "charged": delta,
                    "proxy": proof[0]["name"],
                }
            )
        finally:
            if wh("holo").get("name") == name:
                actions.close_build_gun(SESSION)


def paused(db):
    row = db.execute("select v from settings where key='paused'").fetchone()
    return row and row[0] == "1"


def freight_ready(st):
    """Only the game can confirm an occupied vehicle under local authority."""
    if st.get("session") != SESSION or st.get("paused") is not False or not st.get("epoch"):
        return False
    if st.get("mode") == "foot":
        return st.get("dead") is False
    return st.get("mode") == "wheeled_vehicle" and st.get("vehicle_freight") is True


ENGINE_DOCK = "Build_StorageContainerMk1_C_2147417352"
ENGINE_ITEM = "Desc_SpaceElevatorPart_4_C"
ENGINE_LINES = ("2147209004", "2147451398")


def stage_engines(db, api):
    """Opt-in rocket stock. Any unexplained bin change or unconfirmed move holds dispatch."""
    import actions
    ledger = db.execute("select v from settings where key='engine_stage'").fetchone()
    if not ledger or paused(db):
        return ""
    state = json.loads(ledger[0])
    if state.get("pending"):
        return "Inspect previous engine dispatch"
    elevator, = api("getSpaceElevator")
    item, = [v for v in elevator["CurrentPhase"] if v["ClassName"] == "Desc_SpaceElevatorPart_8_C"]
    if item["RemainingCost"] != 250 or item["TotalCost"] != 250:
        return "Review remaining rocket orders"
    bins = {v["ID"]: v["Inventory"] for v in api("getStorageInv")}
    def count(rows, code):
        need(all(v["ClassName"] == code for v in rows), "Check staging bin contents")
        return sum(v["Amount"] for v in rows)
    have = count(bins[ENGINE_DOCK], ENGINE_ITEM)
    if have != state["stored"]:
        return f"Check engine receipt · expected {state['stored']}, observed {have}"
    if have >= 625:
        return "625 engines in staging · confirm rocket intake"
    machines = {v["ID"]: v for v in api("getFactory")}
    ready, rates = [], []
    lot = min(50, 625 - have)
    for side in ENGINE_LINES:
        m = machines["Build_ManufacturerMk1_C_" + side]
        need(m["Recipe"] == "Modular Engine" and m["PowerInfo"]["CircuitID"] == 8,
             "Check propulsion producers")
        n = count(m["OutputInventory"], ENGINE_ITEM)
        if n == lot:
            ready.append(side)
        rates.append(m["production"][0]["CurrentProd"])
    status = f"Rocket staging {have}/625 · {sum(rates):.2f} engines/min"
    if not ready:
        return status
    grid, = [g for g in api("getPower") if g["AssociatedCircuits"] == [8]]
    if (grid["FuseTriggered"] or grid["BatteryPercent"] < 95 or grid["BatteryOutput"] > 0
            or grid["PowerCapacity"] - grid["PowerConsumed"] < 120):
        return "Waiting for circuit 8 reserve · " + status
    if (count(bins["Build_StorageContainerMk2_C_2147267363"], "Desc_Motor_C") < 700 or
            count(bins["Build_StorageContainerMk2_C_2147267616"], "Desc_Rubber_C") < 800):
        return "Protect motor and rubber stock · " + status
    side = ready[0]
    with actions.bridge() as client, contextlib.ExitStack() as stack:
        stack.callback(actions.client_scope.reset, actions.client_scope.set(client))
        st = actions.status()
        if not freight_ready(st):
            return status
        stack.callback(actions.epoch_scope.reset, actions.epoch_scope.set(st["epoch"]))

        def send(**kw):
            return actions.call("warehouse", session=SESSION, op="engine_stage", side=side, **kw)

        pre = send()
        if (pre["quantity"] != lot or pre["before"] != have or pre["current"] != .5
                or pre["pending"] != .5 or paused(db)):
            return "Check live engine output · " + status
        need(pre["source"] == "Build_ManufacturerMk1_C_" + side and pre["destination"] == ENGINE_DOCK
             and pre["item"] == ENGINE_ITEM and 0 <= pre["slot"] < 24 and not db.in_transaction,
             "Check engine lot")
        trip = dict(stored=have, pending=lot, line=side, requested=int(time.time()), epoch=st["epoch"])
        setting(db, "engine_stage", json.dumps(trip))
        r = send(commit=True, command="stage", slot=pre["slot"], expected=lot, before=have)
        need(r.get("moved") == lot and r["before"] == have and r["source"] == pre["source"]
             and r["destination"] == ENGINE_DOCK, "Check engine receipt")
        note = f"Line {side} sent {lot} engines · {have + lot}/625 staged"
        setting(db, "engine_stage", json.dumps(dict(trip, pending=0, stored=have+lot)))
        db.execute("insert into events values('p4-engines','waiting',?,unixepoch())", (note,))
        return note


def service_wiring(db, api):
    """At most one W1 transfer, only after save acceptance and live identity checks."""
    import actions
    machines = {m["ID"]:m for m in api("getFactory")}
    bins = {v["ID"]:v["Inventory"] for v in api("getStorageInv")}
    dock = "Build_StorageContainerMk2_C_214610817"
    acu = "Build_ManufacturerMk1_C_2147395437"
    pipe = "Build_ConstructorMk1_C_2147106556"
    steel, wire = "Desc_SteelPipe_C", "Desc_SpaceElevatorPart_3_C"
    def count(rows, item):
        return sum(r["Amount"] for r in rows if r["ClassName"] == item)
    def rate(key, recipe):
        m = machines[key]
        need(m["Recipe"] == recipe and not m["PowerInfo"]["FuseTriggered"], "Check " + recipe)
        return m["production"][0]["CurrentProd"]
    made = sum(rate("Build_AssemblerMk1_C_214610"+key, "Automated Wiring") for key in ("8272","8173"))
    ctl = rate(acu,"Adaptive Control Unit")
    stator = machines["Build_AssemblerMk1_C_2146108273"]
    need(stator["Recipe"]=="Stator" and machines[pipe]["Recipe"]=="Steel Pipe","Check W1 feeds")
    need(all(i["ClassName"]==wire for i in bins[dock+"0"]) and
         all(i["ClassName"]==steel for i in bins[dock+"1"]), "Check W1 stock")
    have, dest = count(bins[dock+"0"],wire), count(machines[acu]["InputInventory"],wire)
    ready = count(machines[pipe]["OutputInventory"],steel)
    status = f"W1 {made:.2f}/5 wiring/min · ST-103 {have} · ACU {ctl:.2f}/1 per min"
    prior = db.execute("select v from settings where key='w1_freight'").fetchone()
    if prior and not json.loads(prior[0]).get("moved"):
        return "Review W1 manifest · "+status
    if paused(db):
        return status
    finished = count(machines[acu]["OutputInventory"], "Desc_SpaceElevatorPart_5_C")
    if phase5_active(api):
        return f"Phase 4 closed · W1 freight held · {finished} ACU ready · " + status
    paid, _ = delivery_status(api, "p4-ads")
    if finished >= 20 and paid:
        return f"E1 paid · W1 freight held · {finished} ACU ready · " + status
    # Favor near-empty ACU inputs. The old wiring line keeps its own conveyor.
    if have and dest < 10 and have + dest >= 5:
        code, src, target, label = wire, dock+"0", acu, "wiring"
    elif not bins[dock+"1"] and ready >= 196 and count(stator["InputInventory"],steel)<=140:
        code, src, target, label = steel, pipe, dock+"1", "pipe"
    else:
        return status
    with actions.bridge() as client, contextlib.ExitStack() as stack:
        stack.callback(actions.client_scope.reset,actions.client_scope.set(client))
        st=actions.status()
        if not freight_ready(st):
            return status
        stack.callback(actions.epoch_scope.reset,actions.epoch_scope.set(st["epoch"]))
        def send(**kw):
            return actions.call("warehouse", session=SESSION, op="w1_supply", item=code, **kw)
        pre=send()
        if pre.get("wait") or paused(db):
            return status
        n=pre["quantity"]
        need(pre["source"]==src and pre["destination"]==target and pre["item"]==code and
             (196<=n<=200 if code==steel else 0<=pre["before"]<10 and 1<=n<=50-pre["before"])
             and not db.in_transaction,"Check W1 load")
        trip=dict(pre,requested=int(time.time()),epoch=st["epoch"])
        setting(db,"w1_freight",json.dumps(trip))
        receipt=send(commit=True,slot=pre["slot"],expected=n,before=pre["before"],original=pre.get("original",n))
        # The only wait responses in w1_supply precede the native move.
        # Timeouts, unexpected responses and ambiguous moves still hold.
        if set(receipt)=={"wait"} and receipt["wait"] in {
            "pipe reserve","ST-102 loaded","lot","space","changed lot"
        }:
            setting(db,"w1_skipped",json.dumps(dict(trip,reason=receipt["wait"])))
            db.execute("delete from settings where key='w1_freight'")
            return "W1 stock changed before dispatch · "+status
        need(receipt.get("moved")==n and receipt["source"]==src and receipt["destination"]==target,
             "Check W1 movement")
        setting(db,"w1_freight",json.dumps(dict(trip,moved=n)))
        note=f"W1 delivered {n} {label}"
        db.execute("insert into events values('p4-wiring','waiting',?,unixepoch())",(note,))
        return note+" · "+status


def magnet_budget(db, remaining, machines, stores):
    """Terminal E1 lots. Count finished pairs once and keep existing rods first."""
    item = NORTH["p4-mfg"][0]
    rod = "Desc_ElectromagneticControlRod_C"
    asm, bin_id = "Build_AssemblerMk1_C_214658", "Build_StorageContainerMk2_C_214658"

    def amount(rows, code):
        return sum(i["Amount"] for i in rows if i["ClassName"] == code)

    gen, control = machines[asm+"7642"], machines[asm+"7643"]
    need(gen["Recipe"] == "Magnetic Field Generator" and control["Recipe"] == "Electromagnetic Control Rod",
         "Check E1 generator recipes")
    finished = amount(stores[bin_id+"7385"], item) + amount(gen["OutputInventory"], item)
    row = db.execute("select v from settings where key='north_freight'").fetchone()
    if row:
        trip = json.loads(row[0])
        if trip.get("job") == "p4-mfg" and not trip.get("accepted"):
            finished += max(0, trip["target"] - (500 - remaining))
    pairs = max(0, remaining - finished) // 2
    rods = amount(gen["InputInventory"], rod) + amount(control["OutputInventory"], rod)
    # A pair can still be on either internal belt. Wait for idle and
    # remeasure before authorizing the last rod batch.
    rod_pairs = max(0, pairs - rods // 2)
    if rod_pairs and (control["IsProducing"] or gen["IsProducing"]):
        rod_pairs -= 1
    return {"Desc_Stator_C": 3*rod_pairs, "Desc_CircuitBoardHighSpeed_C": 2*rod_pairs,
            "Desc_SpaceElevatorPart_2_C": 5*pairs}


def service_magnets(db, api):
    """One surveyed inlet at a time. Leave ambiguous receipts for inspection."""
    import actions
    if paused(db):
        return ""
    row = db.execute("select v from settings where key='magnet_feed'").fetchone()
    if row and not json.loads(row[0]).get("moved"):
        return "Review E1 input receipt"
    elevator, = api("getSpaceElevator")
    part, = [p for p in elevator["CurrentPhase"] if p["ClassName"] == NORTH["p4-mfg"][0]]
    need(part["TotalCost"] == 500, "Check phase")
    machines = {m["ID"]: m for m in api("getFactory")}
    stores = {s["ID"]: s["Inventory"] for s in api("getStorageInv")}
    def amount(rows, code):
        return sum(i["Amount"] for i in rows if i["ClassName"] == code)
    asm, bin_id = "Build_AssemblerMk1_C_214", "Build_StorageContainerMk2_C_214"
    stator = "Desc_Stator_C"
    stock = amount(machines[asm+"7122116"]["InputInventory"], stator)
    motors = amount(stores[bin_id+"7267363"], "Desc_Motor_C")
    remaining = part["RemainingCost"]
    need(0 <= remaining <= 500, "Check generator balance")
    budget = magnet_budget(db, remaining, machines, stores) if remaining <= 24 else None
    enough = budget is not None and amount(machines[asm+"6587643"]["InputInventory"], stator) >= budget[stator]
    restore = enough or motors < 500 or stock >= 48
    share = not restore and stock <= 12 and motors >= 700
    routes = [
        (stator, "7122116", "6587527", "6587643", 6, 0),
        ("Desc_SpaceElevatorPart_2_C", "6263553", "6587387", "6587642", 15, 50),
        ("Desc_CircuitBoardHighSpeed_C", "7227265", "6587529", "6587643", 12, 100),
    ]
    with actions.bridge() as client, contextlib.ExitStack() as stack:
        stack.callback(actions.client_scope.reset, actions.client_scope.set(client))
        st = actions.status()
        if not freight_ready(st):
            return ""
        stack.callback(actions.epoch_scope.reset, actions.epoch_scope.set(st["epoch"]))
        def send(op, **kw):
            return actions.call("warehouse", session=SESSION, op=op, **kw)
        if restore or share:
            speed = send("motor_share")
            expected = 0.1 if restore else 1
            if all(abs(speed[k]-expected)<0.001 for k in ("current","pending")) and not paused(db):
                send("motor_share", command="restore" if restore else "share", commit=True)
                return "Motor clock restored" if restore else "Sharing stators with E1"
        for code, src, dock, machine, limit, lot in routes:
            at_inlet = amount(machines[asm+machine]["InputInventory"], code)
            if budget is not None and at_inlet >= budget[code]:
                continue
            if stores[bin_id+dock] or at_inlet > limit:
                continue
            if (lot and amount(machines[asm+src]["OutputInventory"],code)!=lot) or (not lot and stock<7):
                continue
            # The two finished-goods output slots can only release whole
            # stacks. Stators can split at the dock and return the reserve.
            cap = {}
            if budget is not None and not lot:
                cap = {"statorCap": min(12, 3 * ((budget[code] - at_inlet + 2) // 3))}
            pre = send("magnet_supply", item=code, **cap)
            if pre.get("wait"):
                continue
            n = pre["quantity"]
            need(pre["item"]==code and pre["source"]==asm+src and pre["destination"]==bin_id+dock
                 and (n==lot if lot else n in (3,6,9,12) and n <= cap.get("statorCap", 12) and pre["available"]-n>=4)
                 and 0<=pre["before"]<=limit and not db.in_transaction, "Check E1 generator lot")
            if paused(db):
                return ""
            trip = dict(pre, requested=int(time.time()), epoch=st["epoch"])
            setting(db, "magnet_feed", json.dumps(trip))
            result = send("magnet_supply", item=code, commit=True, quantity=n, slot=pre["slot"],
                          expected=pre["available"], before=pre["before"], **cap)
            if result.get("wait") in {"changed","loaded","reserve","empty","stocked","in transit"}:
                db.execute("delete from settings where key='magnet_feed'")
                return "Recheck E1 stock"
            need(result.get("moved")==n and result["destination"]==bin_id+dock, "Check E1 generator receipt")
            setting(db, "magnet_feed", json.dumps(dict(trip,moved=n)))
            label = {0:"stators",50:"frameworks",100:"AI limiters"}[lot]
            note = f"E1 received {n} {label}"
            db.execute("insert into events values('p4-mfg','waiting',?,unixepoch())",(note,))
            return note
    return f"Motor inlet {stock} stators"


def supply_e1(db, api):
    """Supply one input per tick. Native preflight checks the entire empty route."""
    import actions
    if paused(db):
        return "E1 on hold"
    ads_observation(api)
    phase, = api("getSpaceElevator")
    part, = [q for q in phase["CurrentPhase"] if q["ClassName"] == "Desc_SpaceElevatorPart_7_C"]
    remaining = part["RemainingCost"]
    if not remaining:
        return "E1 order complete"
    machines = {m["ID"]: m for m in api("getFactory")}
    asm = machines["Build_AssemblerMk1_C_2146587530"]
    bins = {s["ID"]: s["Inventory"] for s in api("getStorageInv")}
    def total(items, code):
        return sum(i["Amount"] for i in items if i["ClassName"] == code)
    prefix = "Build_StorageContainerMk2_C_"
    # Normal refills use full stacks. The caller requires an empty north
    # receiver and no pending ADS manifest. Reserve one cycle on the output
    # belt (shorter than a cycle) and the active assembler cycle separately.
    product = part["ClassName"]
    unshipped = total(bins[prefix+"2146587386"], product) + total(asm.get("OutputInventory", []), product)
    cycles = max(0, remaining - unshipped - int(asm["IsProducing"]) - 1)
    review = False
    row = db.execute("select v from settings where key='e1_inbound'").fetchone()
    if row and not json.loads(row[0]).get("moved"):
        return "Check last E1 input manifest"
    # A fully supplied terminal lot needs no further issues. Count sets
    # still in AS-103 separately from finished systems awaiting freight.
    if remaining <= 30:
        ready = min(total(asm["InputInventory"], "Desc_SpaceElevatorPart_5_C") // 2,
                    total(asm["InputInventory"], "Desc_ComputerSuper_C"))
        if ready + unshipped >= remaining:
            return f"E1 final inputs covered · {ready} sets in AS-103 · {unshipped} awaiting freight"
    for code, source, dest, level, batch, label in (
        ("Desc_SpaceElevatorPart_5_C", "2147395437", "2146587528", 34, 20, "ACU"),
        ("Desc_ComputerSuper_C", "2147447445", "2146587388", 17, 10, "SC"),
    ):
        inputs = total(asm["InputInventory"], code)
        if bins[prefix+dest] or inputs > level:
            continue
        if label == "ACU" and inputs <= 10:
            batch = 10  # Five or fewer ADS cycles. Also checked on the game thread.
        src = "Build_ManufacturerMk1_C_" + source
        n = total(machines[src]["OutputInventory"], code)
        per_cycle = 2 if label == "ACU" else 1
        # The final transfer may be smaller than a batch. The native
        # preview and commit both verify an empty outlet and inbound lane.
        final = {}
        quantity = n
        # AS-103 retains both ingredients until the cycle completes.
        # The active cycle is already included in the reported input stock.
        # Unlike bulk lots, terminal releases verify every outbound slot.
        need_now = remaining * per_cycle - inputs
        if remaining <= 30 and not unshipped and 0 < need_now <= n:
            row_north = db.execute("select v from settings where key='north_freight'").fetchone()
            if row_north and not json.loads(row_north[0]).get("accepted"):
                return "Wait for north freight receipt"
            need(phase.get("ID") == "Build_SpaceElevator_C_2147315430", "Check terminal freight")
            quantity = need_now
            final = dict(finish=remaining, request=quantity, held=inputs, active=asm["IsProducing"])
        elif n < batch:
            continue
        elif n + inputs > per_cycle * cycles:
            review = True
            continue
        if label == "SC" and inputs > 12 and sum(total(bins[prefix+k], code) for k in ("2147267420","2147267419")) < 50:
            return "HM-1 reserve"
        with actions.bridge() as client, contextlib.ExitStack() as stack:
            stack.callback(actions.client_scope.reset, actions.client_scope.set(client))
            st = actions.status()
            if not freight_ready(st):
                return "E1 waiting for game"
            stack.callback(actions.epoch_scope.reset, actions.epoch_scope.set(st["epoch"]))
            def send(**kw):
                return actions.call("warehouse", session=SESSION, op="e1_supply", item=code, **final, **kw)
            pre = send()
            if pre.get("wait"):
                continue
            need(pre["source"] == src and pre["destination"] == prefix+dest and pre["item"] == code
                 and pre["quantity"] == quantity <= n <= 50 and pre.get("available",n)==n, "Recheck E1 input")
            # Inbound belts and bin are checked in-game during preview.
            # Recheck the measured input balance before committing.
            if not final and n + pre.get("inputs", inputs) > per_cycle * cycles:
                review = True
                continue
            if final:
                need(pre["inputs"] == inputs, "Recheck final E1 inventory")
            if paused(db):
                return "E1 paused"
            need(not db.in_transaction, "E1 manifest needs autocommit")
            trip = dict(pre, requested=int(time.time()), epoch=st["epoch"])
            setting(db, "e1_inbound", json.dumps(trip))
            reply = send(commit=True, expected=n, inputs=pre.get("inputs", inputs))
            if reply.get("wait") in {"changed", "in transit", "bin loaded", "empty", "batch", "reserve"} and not reply.get("moved"):
                # These responses precede the native move. Unknown errors
                # retain the durable manifest and require reconciliation.
                if row:
                    setting(db, "e1_inbound", row[0])
                else:
                    db.execute("delete from settings where key='e1_inbound'")
                return "Recheck E1 stock"
            need(reply["moved"] == quantity, "Inspect E1 transfer")
            trip["moved"] = quantity
            setting(db, "e1_inbound", json.dumps(trip))
            note = f"E1 received {quantity} {label}"
            db.execute("insert into events values('p4-ads','waiting',?,unixepoch())", (note,))
            return note
    return "E1 final batches need review" if review or cycles < 10 else ""


PHASE4_TARGETS = {"p4-ads": 500, "p4-mfg": 500, "p4-rockets": 250, "p4-pasta": 100}
NORTH = {
    "p4-rockets": ("Desc_SpaceElevatorPart_8_C", "2147123306", "rockets", "T2 ST-105"),
    "p4-pasta": ("Desc_SpaceElevatorPart_9_C", "2146892724", "pasta", "C8 dispatch"),
    "p4-ads": ("Desc_SpaceElevatorPart_7_C", "2146587386", "ADS", "ST-106"),
    "p4-mfg": ("Desc_SpaceElevatorPart_6_C", "2146587385", "MFG", "ST-107"),
}


def delivery_status(api, job):
    """Count only items already credited by the elevator."""
    goal = PHASE4_TARGETS[job]
    code = NORTH[job][0]
    elevator, = api("getSpaceElevator")
    need(elevator["ID"] == "Build_SpaceElevator_C_2147315430", "Check elevator")
    matches = [v for v in elevator["CurrentPhase"] if v["ClassName"] == code]
    need(len(matches) == 1, "Check Phase 4 elevator order")
    part = matches[0]
    left = part["RemainingCost"]
    need(part["TotalCost"] == goal and 0 <= left <= goal, "Check phase")
    return left == 0, f"Elevator {goal-left}/{goal}"


def powder_reserve(api, inlet, supplied=False):
    """Only count powder in C8 and its dedicated supply dock, never items on belts."""
    source, = [r for r in api("getStorageInv") if r["ID"] == "Build_StorageContainerMk2_C_2147230557"]
    powder = inlet + sum(i["Amount"] for i in source["Inventory"] if i["ClassName"] == "Desc_CopperDust_C")
    elevator, = api("getSpaceElevator")
    part, = [p for p in elevator["CurrentPhase"] if p["ClassName"] == NORTH["p4-pasta"][0]]
    remaining = part["RemainingCost"]
    need(0 <= remaining <= part["TotalCost"] == 100, "Check pasta order")
    if supplied:
        # Clock alone cannot establish W1 deliveries. Allow an immediate
        # 200-unit draw, then four minutes of C6 receipts between batches.
        intervals = max(0, remaining - 1)
        required = remaining * 200
        independent = powder + intervals * 4 * 40 - required
        assisted = powder + intervals * 4 * 47 - required
        flag = " · check 40% fallback" if independent < 400 else ""
        return (f"powder {powder} · final balance at 40/min from C6 alone {independent}"
                f" · if W1 supports 47/min {assisted}{flag}")
    # At 42%, C8 uses 42/min. Allow 39.5/min instead of C6's rated 40.
    floor = powder - math.ceil(remaining * 2.5 / .21)
    flag = " · check 40% fallback" if floor < 400 else ""
    return f"powder {powder} · projected balance {floor} at 39.5/min{flag}"


def final_line(api, key):
    site, actor, recipe = {
        "p4-pasta": ("C8", "Build_HadronCollider_C_2146913520", "Nuclear Pasta"),
        "p4-rockets": ("T2", "Build_ManufacturerMk1_C_2147123396", "Thermal Propulsion Rocket")
    }[key]
    m, = [v for v in api("getFactory") if v["ID"] == actor]
    grid = m["PowerInfo"]
    need(m["Recipe"] == recipe and grid["CircuitID"] == 3 and not grid["FuseTriggered"],
         "Inspect " + site + " feeder and recipe")
    held = {v["ClassName"]:v["Amount"] for v in m["InputInventory"]}
    missing = [v["Name"] for v in m["ingredients"] if held.get(v["ClassName"],0)<v["Amount"]]
    state = "running" if m["IsProducing"] else ("low " + ", ".join(missing) if missing else "check cycle")
    out, = [v for v in m["production"] if v["ClassName"]==NORTH[key][0]]
    note = f"{site} {state} · {out['CurrentProd']:.2f}/{out['MaxProd']:.2f} per min · {grid['PowerConsumed']:.0f} MW"
    if site == "C8" and abs(m.get("ManuSpeed", 0) - 50) < .01:
        note += " · " + powder_reserve(api, held.get("Desc_CopperDust_C", 0), supplied=True)
    if site == "C8" and abs(m.get("ManuSpeed", 0) - 42) < .01:
        note += " · " + powder_reserve(api, held.get("Desc_CopperDust_C", 0))
    return note



def dispatch_north(db, api, job="p4-ads"):
    """One Input5 manifest at a time. No second shipment until live elevator acceptance."""
    code, bin_id, title, tag = NORTH[job]
    elevator, = api("getSpaceElevator")
    need(elevator["ID"] == "Build_SpaceElevator_C_2147315430", "Check elevator identity")
    part, = [v for v in elevator["CurrentPhase"] if v["ClassName"] == code]
    goal = PHASE4_TARGETS[job]
    left = part["RemainingCost"]
    need(part["TotalCost"] == goal and 0 <= left <= goal, "Check Phase 4")
    received = goal - left
    row = db.execute("select v from settings where key='north_freight'").fetchone()
    if row:
        trip = json.loads(row[0])
        # V1 manifests predate the second product. Only the matching ledger
        # may release a shipment, even when a receipt timed out at the dock.
        owner = trip.get("job", "p4-ads")
        need(owner in NORTH, "Unknown north shipment")
        if owner != job:
            previous, = [v for v in elevator["CurrentPhase"] if v["ClassName"] == NORTH[owner][0]]
            previous_goal = PHASE4_TARGETS[owner]
            need(previous["TotalCost"] == previous_goal and 0 <= previous["RemainingCost"] <= previous_goal, "Check earlier cargo")
            if not trip.get("accepted"):
                return "North awaiting " + NORTH[owner][2]
            need(previous_goal-previous["RemainingCost"] >= trip["target"], "Earlier save loaded. Reconcile north shipment")
        else:
            need(received >= trip["before"], "Earlier save loaded. Reconcile north shipment")
            if received < trip["target"]:
                return f"North awaiting elevator {received}/{trip['target']}"
            if not trip.get("accepted"):
                trip["accepted"] = int(time.time())
                setting(db, "north_freight", json.dumps(trip))
                db.execute("insert into events values(?,'waiting',?,unixepoch())",
                           (job, f"North {title} shipment accepted at {received}/{goal}"))
                return f"North accepted {received}/{goal}"
    if not left or paused(db):
        return "North on hold"
    stocks = {b["ID"]: b["Inventory"] for b in api("getStorageInv")}
    items = stocks["Build_StorageContainerMk2_C_" + bin_id]
    if not items or stocks["Build_StorageContainerMk1_C_2146461260"]:
        return "North waiting"
    need(all(i["ClassName"] == code for i in items), "Mixed product bin")
    total = sum(i["Amount"] for i in items)
    count = min(total, 50)
    need(0 < count <= left, "Split final stack at " + tag)
    import actions
    with actions.bridge() as client, contextlib.ExitStack() as stack:
        stack.callback(actions.client_scope.reset, actions.client_scope.set(client))
        st = actions.status()
        if not freight_ready(st):
            return "North waiting for game"
        stack.callback(actions.epoch_scope.reset, actions.epoch_scope.set(st["epoch"]))
        def send(**kw):
            return actions.call("warehouse", session=SESSION, op="e1_dispatch", item=code,
                                quantity=count, remaining=left, **kw)
        preview = send()
        if preview == {"wait": "changed", "moved": 0}:
            return "Recheck north stock"
        need(preview["source"] == total and preview["quantity"] == count, "Recheck cargo at " + tag)
        if paused(db):
            return "North paused"
        trip = dict(job=job, before=received, target=received+count, requested=int(time.time()), epoch=st["epoch"])
        # SQLite uses autocommit. Leave a durable hold even if a game call times out.
        need(not db.in_transaction, "North manifest needs autocommit")
        setting(db, "north_freight", json.dumps(trip))
        result = send(commit=True, expected=total)
        if result == {"wait": "changed", "moved": 0}:
            if row:
                setting(db, "north_freight", row[0])
            else:
                db.execute("delete from settings where key='north_freight'")
            return "Recheck north stock"
        need(result["moved"] == count, "Review freight receipt")
        trip["moved"] = count
        setting(db, "north_freight", json.dumps(trip))
        return f"North loaded {count} {title}"


MATTER_STOCK = {
    "Desc_ModularFrameFused_C": ("N2 frames", "2146934603", 100),
    "Desc_ModularFrameLightweight_C": ("R1 radio units", "2146645565", 250),
    "Desc_CoolingSystem_C": ("N3 coolers", "2145915062", 500),
}


def phase5_active(api):
    """Only the full order identifies the new phase. Pasta is shared by both."""
    (tower,) = api("getSpaceElevator")
    orders = tower["CurrentPhase"]
    need(tower["ID"] == "Build_SpaceElevator_C_2147315430", "Check elevator")
    return (
        len(orders) == 4
        and {r["ClassName"]: r["TotalCost"] for r in orders}
        == {
            f"Desc_SpaceElevatorPart_{n}_C": count
            for n, count in ((9, 1000), (10, 1000), (11, 200), (12, 256))
        }
    )


def matter_stock(api):
    """Report only the dedicated outbound docks. No stock movement or payment."""
    need(phase5_active(api), "Check Phase 5 order")
    (tech,) = [r for r in api("getSchematics") if r["ID"] == "Schematic_9-1_C"]
    need(
        not tech["Purchased"] and len(tech["Cost"]) == len(MATTER_STOCK),
        "Review Matter Conversion milestone",
    )
    costs = {r["ClassName"]: (r["TotalCost"], r["RemainingCost"]) for r in tech["Cost"]}
    stores = api("getStorageInv")
    result = {}
    for code, (label, dock, target) in MATTER_STOCK.items():
        total, left = costs[code]
        need(
            total == target and isinstance(left, int) and 0 <= left <= total,
            "Review cost of " + label,
        )
        (row,) = [r for r in stores if r["ID"] == "Build_StorageContainerMk2_C_" + dock]
        need(
            all(
                v["ClassName"] == code
                and isinstance(v["Amount"], int)
                and v["Amount"] >= 0
                for v in row["Inventory"]
            ),
            "Inspect " + label,
        )
        held = sum(v["Amount"] for v in row["Inventory"])
        result[code] = (label, held, left)
    return result


def matter_observation(api):
    parts, gaps = [], []
    for label, held, left in matter_stock(api).values():
        parts.append(f"{label} {held}/{left}")
        if held < left:
            gaps.append(f"{left - held} {label}")
    status = (
        "Short " + ", ".join(gaps)
        if gaps
        else "Check freight and unlocks before release"
    )
    return " · ".join(["Dock stock / unpaid", *parts, status])


def tick(db, api=None):
    if paused(db):
        return "paused"
    old = db.execute("select id from jobs where state='running'").fetchone()
    if old:
        set_state(
            db, old[0], "review", "Interrupted. Inspect receipts before continuing"
        )
        return "review"
    if not db.execute("select 1 from jobs limit 1").fetchone():
        return "no jobs"
    api = api or api_cache()
    info = api("getSessionInfo")
    if info["SessionName"] != SESSION or info["IsPaused"]:
        reset_samples(db)
        return "waiting for game"
    for job in db.execute(
        "select * from jobs where state in ('queued','waiting') order by rank,rowid"
    ).fetchall():
        key = job["id"]
        deps = [d for d in json.loads(job["requires"]) if get(db, d)["state"] != "done"]
        if deps:
            set_state(db, key, "waiting", "Needs " + ", ".join(deps))
            continue
        p = json.loads(job["params"])
        if job["kind"] == "stamp":
            if paused(db):
                return "paused"
            if db.execute("select 1 from jobs where state='review'").fetchone():
                continue
            set_state(db, key, "running", "Inspecting game and placement")
            try:
                ok, note = deploy(db, job, p, api)
            except Exception as e:  # noqa: BLE001 - every uncertain game dispatch goes to review.
                # Detailed local errors can include machine paths. Only share
                # controlled validation messages and failure classes with chat.
                why = (
                    str(e)[:220]
                    if type(e) is ValueError
                    else type(e).__name__ + " · inspect the local game and receipt"
                )
                set_state(db, key, "review", why)
                return key + " review"
        else:
            try:
                ok, note = check(job["kind"], p, api)
                if key == "p5-handover" and job["kind"] == "field":
                    ok, note = False, matter_observation(api) + " · " + note
                if key == "p4-engines" and job["kind"] == "field":
                    try:
                        message = stage_engines(db, api)
                        if message:
                            note = message + " · " + note
                    except Exception as exc:
                        note = "Check engine dispatch · " + type(exc).__name__ + " · " + note
                if key == "p4-wiring" and p.get("w1") is True:
                    try:
                        note = service_wiring(db,api)+" · "+note
                    except Exception as exc:
                        note = "Check W1 dispatch · "+type(exc).__name__+" · "+note
                if p.get("north") is True and (
                        (key in ("p4-rockets", "p4-pasta") and job["kind"] == "field") or
                        (key == "p4-ads" and p.get("observe") == "e1") or
                                               (key == "p4-mfg" and p.get("observe") == "magnet")):
                    try:
                        complete, delivered = delivery_status(api, key)
                        if key in ("p4-rockets", "p4-pasta"):
                            note = delivered + " · " + final_line(api,key) + " · " + note
                        north = dispatch_north(db, api, key)
                        note = north + " · " + note
                        if complete and (north == "North on hold" or north.startswith("North accepted")):
                            ok, note = True, delivered + " · confirmed by the Space Elevator"
                    except Exception as exc:
                        note = "Inspect elevator freight · " + type(exc).__name__ + " · " + note
                    else:
                        if not complete and key == "p4-mfg" and p.get("refill") is True:
                            try:
                                feed = service_magnets(db, api)
                                if feed:
                                    note = feed + " · " + note
                            except Exception as exc:
                                note = "Inspect generator supplies · " + type(exc).__name__ + " · " + note
                        if key == "p4-ads" and p.get("refill") is True and north == "North waiting":
                            try:
                                resupply = supply_e1(db, api)
                                if resupply:
                                    note = resupply + " · " + note
                            except Exception as exc:
                                note = "Inspect E1 inputs · " + type(exc).__name__ + " · " + note
            except (KeyError, StopIteration, ValueError) as e:
                ok, note = False, "Check unavailable · " + str(e)[:120]
            if job["kind"] in ("rate", "generation"):
                if ok:
                    now = time.time()
                    since = (
                        p["_since"]
                        if "_since" in p and 0 <= now - p.get("_last", 0) <= 80
                        else now
                    )
                    db.execute(
                        "update jobs set params=? where id=?",
                        (json.dumps({**p, "_since": since, "_last": now}), key),
                    )
                    ok = now - since >= 180
                    note += " · " + str(min(180, int(now - since))) + "/180 s"
                elif "_since" in p:
                    p.pop("_since")
                    p.pop("_last", None)
                    db.execute(
                        "update jobs set params=? where id=?", (json.dumps(p), key)
                    )
        set_state(db, key, "done" if ok else "waiting", note)
        if ok:
            return key + " done"
    return "waiting"


# Additional units after the signed first releases (80 motor sets, 20 cube sets,
# 300 coolant + 100 frames + 50 engines + 6 motors at T2). One lane per tick.
# Item, source bin, destination bin, remaining order, reserve, batch.
P4_LANES = {
    "T2turbo": ("MotorLightweight", 2147442579, 2147123307, 244, 0, 2),
    "T1radio": ("ModularFrameLightweight", 2146645565, 2147442581, 460, 30, 20),
    "T1cool": ("CoolingSystem", 2145915062, 2147442583, 920, 100, 40),
    "T1motor": ("Motor", 2147267363, 2147442582, 920, 700, 40),
    "T1rubber": ("Rubber", 2147267616, 2147442580, 5520, 800, 200),
    "T2engine": ("SpaceElevatorPart_4", 2147417352, 2147123308, 575, 0, 50),
    "C7frame": ("ModularFrameFused", 2146934603, 2146979626, 80, 50, 20),
    "C7radio": ("ModularFrameLightweight", 2146645565, 2146979625, 160, 50, 20),
    "T2frame": ("ModularFrameFused", 2146934603, 2147123309, 150, 75, 50),
    "T2cool": ("CoolingSystem", 2145915062, 2147123310, 450, 160, 50),
}


def cooling_pairs(ledger):
    """Remaining cooling orders after the initial T2 stock and 100 additional units."""
    issued = ledger["issued"]
    motors = P4_LANES["T1cool"][3] - issued["T1cool"]
    rockets = P4_LANES["T2cool"][3] - issued["T2cool"]
    if 0 <= motors <= 400 and 0 < rockets <= 350 and motors % 40 == 0 and (rockets == 350 or rockets % 30 == 0):
        return motors, rockets


def lot_size(route, ledger):
    _, _, _, budget, _, batch = P4_LANES[route]
    left = budget - ledger["issued"][route]
    if route == "T2cool" and cooling_pairs(ledger) and left <= 300:
        # Five T2 cycles make ten rockets. The corresponding ten T1 cycles
        # take one standard 40-unit issue. Keep both original source floors.
        batch = 30
    return min(left, batch)


def reserve_rocket_cooling(ledger, bins, machines):
    """Protect the next rocket lot when sharing N3 with motor production."""
    item, src, dst, budget, reserve, lot = P4_LANES["T2cool"]
    left = budget - ledger["issued"]["T2cool"]
    if left <= 0 or not machines:
        return False
    prefix = "Build_StorageContainerMk2_C_"
    receiving = bins.get(prefix+str(dst))
    if receiving is None:
        return False
    stock = bins.get(prefix+str(src), [])
    code = "Desc_"+item+"_C"
    n = sum(v["Amount"] for v in stock if v["ClassName"] == code)
    target = reserve + lot_size("T2cool", ledger)
    if n < 140 or n >= target + P4_LANES["T1cool"][5]:
        return False
    t1 = machines.get("Build_ManufacturerMk1_C_2147442669", {})
    t2 = machines.get("Build_ManufacturerMk1_C_2147123396", {})
    n3 = machines.get("Build_Blender_C_2145915192", {})
    if (t1.get("Recipe") != "Turbo Motor" or t2.get("Recipe") != "Thermal Propulsion Rocket"
            or n3.get("Recipe") != "Cooling System" or not n3.get("IsProducing")
            or not 0 < t1.get("ManuSpeed",0) <= 60.01 or n3.get("ManuSpeed",0)<47.99):
        return False
    def held(machine):
        return sum(v["Amount"] for v in machine["InputInventory"] if v["ClassName"]==code)
    pair = cooling_pairs(ledger)
    if pair and held(t2) <= 84:
        # Compare uncovered rocket equivalents. T1 needs four per motor,
        # T2 three per rocket. Allow the previous T2 load to clear while
        # rebuilding stock. Never block T1 behind a persistently full dock.
        motors, rockets = pair
        return 3 * motors <= 4 * rockets and (not receiving or n < target)
    if receiving:
        return False
    # At 2.88+/min and 2.4/min draw, allow whole motor cycles plus
    # ten minutes of margin. Re-evaluate on every tick. Never lower a floor.
    wait_cycles = math.ceil(max(0, target-n) * .6 / 2.88)
    return held(t2) <= 84 and held(t1) >= 4*wait_cycles+24


def reserve_cube_radios(ledger, bins, machines):
    """R1 needs ten minutes to bridge the C7 and T1 dispatch thresholds."""
    item, src, dst, budget, floor, lot = P4_LANES["C7radio"]
    left = budget - ledger["issued"]["C7radio"]
    prefix = "Build_StorageContainerMk2_C_"
    if left <= 0 or not machines or bins.get(prefix+str(dst)) != []:
        return False
    code = "Desc_"+item+"_C"
    def count(items):
        return sum(v["Amount"] for v in items if v["ClassName"] == code)
    stock = count(bins.get(prefix+str(src), []))
    if not 50 <= stock < floor + min(lot, left) + P4_LANES["T1radio"][5]:
        return False
    r1 = machines.get("Build_ManufacturerMk1_C_2146645683", {})
    t1 = machines.get("Build_ManufacturerMk1_C_2147442669", {})
    c7 = machines.get("Build_AssemblerMk1_C_2146979627", {})
    if (r1.get("Recipe") != "Radio Control Unit" or not r1.get("IsProducing")
            or r1["production"][0]["CurrentProd"] < 1.95
            or t1.get("Recipe") != "Turbo Motor" or not 0 < t1.get("ManuSpeed",0) <= 32.01
            or c7.get("Recipe") != "Pressure Conversion Cube"):
        return False
    # At 1.2/min T1 holds at least 25 minutes. C7 has at most 32 minutes.
    return count(t1["InputInventory"]) >= 30 and count(c7["InputInventory"]) <= 16


def lot_options(ledger, bins, machines=None):
    """Alternate lanes. No issue if the single-item dock still holds stock."""
    routes = list(P4_LANES)
    order = routes[ledger['cursor']:] + routes[:ledger['cursor']]
    # Turbo motors take longer to travel from dock to machine than any
    # other input. Dispatch each pair first, then resume the rotation.
    order.remove("T2turbo")
    for route in ["T2turbo", *order]:
        desc, src, dst, budget, reserve, batch = P4_LANES[route]
        issued = ledger['issued'][route]
        need(0 <= issued <= budget, "Reconcile lot budget")
        quantity = lot_size(route, ledger)
        if not quantity:
            continue
        item = "Desc_" + desc + "_C"
        source = f"Build_StorageContainerMk{1 if route=='T2engine' else 2}_C_{src}"
        target = f"Build_StorageContainerMk2_C_{dst}"
        stock = bins[source]
        need(all(v['ClassName']==item for v in bins[target]+stock), "Mixed dock " + route)
        n = sum(v['Amount'] for v in stock)
        if route == 'T2engine':
            need(n == budget-issued, "Reconcile staged engines")
        if not bins[target] and n >= quantity+reserve:
            if route == "T1cool" and reserve_rocket_cooling(ledger, bins, machines):
                continue
            if route == "T1radio" and reserve_cube_radios(ledger, bins, machines):
                continue
            yield dict(route=route,source=source,target=target,item=item,quantity=quantity)


def service_lots(db, api):
    import actions
    row = db.execute("select v from settings where key='phase4_lots'").fetchone()
    if not row or paused(db):
        return
    ledger = json.loads(row[0])
    if ledger.get('pending'):
        return "Inspect outstanding Phase 4 lot"
    session = api("getSessionInfo")
    if session["SessionName"] != SESSION or session['IsPaused']:
        return
    need(session['TotalPlayDuration'] >= ledger['play'], "Reconcile save before freight")
    elevator, = api("getSpaceElevator")
    need(elevator['ID']=='Build_SpaceElevator_C_2147315430', "Check elevator")
    if phase5_active(api):
        return
    balances={p['ClassName']:p for p in elevator['CurrentPhase']}
    grid, = [g for g in api("getPower") if g['AssociatedCircuits']==[3]]
    if grid['FuseTriggered'] or grid['BatteryPercent']<90 or grid['PowerCapacity']-grid['PowerConsumed']<150:
        return
    bins = {v['ID']:v['Inventory'] for v in api('getStorageInv')}
    units = {m["ID"]:m for m in api("getFactory")}
    for req in lot_options(ledger,bins,units):
        route = req['route']
        job = 'p4-cubes' if route.startswith('C7') else 'p4-rockets'
        key = 'p4-pasta' if job == 'p4-cubes' else job
        if get(db,job)['state']!='waiting' or get(db,key)['state']!='waiting':
            continue
        part = balances[NORTH[key][0]]
        if part['TotalCost']!=PHASE4_TARGETS[key] or not part['RemainingCost']:
            continue
        with actions.bridge() as client, contextlib.ExitStack() as stack:
            stack.callback(actions.client_scope.reset, actions.client_scope.set(client))
            st=actions.status()
            if not freight_ready(st) or st['epoch']!=ledger['epoch']:
                return "Review Phase 4 save before resupply"
            stack.callback(actions.epoch_scope.reset,actions.epoch_scope.set(st['epoch']))
            def send(**opts):
                return actions.call("warehouse",session=SESSION,op="phase4_lot",**req,**opts)
            quote=send()
            if quote.get("wait"):
                continue
            need(quote['quantity']==req['quantity'] and quote['buffer']==0 and not db.in_transaction,
                 "Check Phase 4 quote")
            if paused(db):
                return
            ledger['pending']=dict(req,quote=quote,at=int(time.time()))
            setting(db,'phase4_lots',json.dumps(ledger))
            r=send(commit=True,slot=quote["slot"],buffer=quote["buffer"],expected=quote["source"])
            if not r.get("wait"):
                need(r["moved"]==req["quantity"],"Check Phase 4 issue")
                ledger["issued"][route]+=r["moved"]
                ledger["play"]=session["TotalPlayDuration"]
                db.execute("insert into events values(?,'waiting',?,unixepoch())",
                           (job, f"Released {r['moved']} to {route} · lot total {ledger['issued'][route]}/{P4_LANES[route][3]}"))
            ledger["pending"]=None
            if route != "T2turbo":
                ledger["cursor"]=(list(P4_LANES).index(route)+1)%len(P4_LANES)
            setting(db,'phase4_lots',json.dumps(ledger))
            return



def worker(db, api=None):
    result = "worker error"
    try:
        result = tick(db, api)
        if result == "waiting":
            try:
                freight_api = api or api_cache()
                import nitrogen_shift
                # N3 may need its own receipt inspected. A clock observation
                # must never interrupt the independent material lanes.
                try:
                    clock_note = nitrogen_shift.service(db, freight_api)
                except Exception as exc:
                    clock_note = "Inspect N3 shift · " + type(exc).__name__
                msg = service_lots(db, freight_api)
                if not msg:
                    import powder_supply
                    msg = powder_supply.run(db, freight_api)
                if msg or clock_note:
                    result = msg or clock_note
            except Exception as exc:
                result = "Inspect Phase 4 resupply · " + type(exc).__name__
    except (OSError, urllib.error.URLError, json.JSONDecodeError):
        reset_samples(db)
        result = "telemetry offline"
    finally:
        setting(db, "heartbeat", int(time.time()))
        setting(db, "worker", result)
    return result


def schedule(db, rows):
    """Use one transaction so a stale ID cannot leave half a schedule on the board."""
    need(isinstance(rows, list) and 1 <= len(rows) <= 10, "Invalid schedule")
    db.execute("begin immediate")
    try:
        seen = set()
        for row in rows:
            key, rank, kind = row["id"], row["rank"], row["action"]
            need(type(rank) is int and 1 <= rank <= 999 and key not in seen, "Check rank or ID")
            seen.add(key)
            if kind == "priority":
                need(get(db, key)["kind"] != "stamp", "Cannot reorder placements")
                manage(db, "priority", [key, rank])
            elif kind == "field":
                manage(db, "add", [key, row["title"], rank, kind,
                        "Discord field order · Requires a build plan and verification"])
            else:
                need(kind in ("stock", "rate"), "Invalid check")
                target = json.dumps({row["item"]: row["quantity"]})
                manage(db, "add", [key, row["title"], rank, kind, target])
        db.commit()
    except Exception:
        db.rollback()
        raise


def stamp_quote(db, req):
    """Only installed files in the locally configured game session can be selected."""
    import actions

    key, name, pose = req["id"], req["name"], req["pose"]
    need(re.fullmatch("[a-z0-9][a-z0-9-]{0,53}", key) and not get(db, key), "Invalid or used ID")
    need(re.fullmatch("HUB-[A-Za-z0-9-]{1,80}", name), "Expected HUB blueprint")
    need(len(pose) == 4 and all(type(n) in (float, int) and math.isfinite(n)
         and abs(n) <= lim for n, lim in zip(pose, [5000, 5000, 2000, 360]))
         and pose[3] % 10 == 0, "Invalid pose")
    config = json.loads((Path.home() / ".config/satisfactory-pilot/viewer.json").read_bytes())
    need(config["session"] == SESSION, "Wrong session")
    folder = (Path(config["directory"]).parent / "blueprints" / SESSION).resolve(strict=True)
    base = folder / name
    for ext in [".sbp", ".sbpcfg"]:
        f = base.with_suffix(ext)
        need(f.resolve(strict=True) == f and f.is_file(), "Check installed pair")
    st = actions.status()
    need(st["session"] == SESSION and not st["paused"], "Game unavailable")
    bp, = [v for v in fetch("getBlueprints") if v["Name"] == name]
    cost = {r["ClassName"]: r["Amount"] for r in bp["BlueprintCost"]}
    need(cost and min(cost.values()) > 0, "No native charge")
    params = dict(base=str(base), sha=digest(base), pose=pose, name=name, epoch=st["epoch"], cost=cost)
    fingerprint = hashlib.sha256(json.dumps([key, params], sort_keys=True).encode()).hexdigest()
    return params, dict(fingerprint=fingerprint, cost=cost, session=SESSION)


def remote_stamp(db, req):
    params, quote = stamp_quote(db, req)
    if "confirm" not in req:
        return quote
    need(req["confirm"] == quote["fingerprint"], "Placement changed since preview")
    db.execute("begin immediate")
    try:
        need(not paused(db) and not db.execute(
            "select 1 from jobs where state in ('running','review') or "
            "(kind='stamp' and state in ('queued','waiting'))").fetchone(), "Resolve prior work")
        add(db, req["id"], "Discord placement · " + params["name"], 4, "stamp",
            dict(params, expires=time.time()+300))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"armed": req["id"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "op",
        choices=[
            "list",
            "board",
            "init",
            "tick",
            "pause",
            "resume",
            "arm",
            "schedule",
            "remote-stamp",
            "history",
            "verify",
            "progress",
            "resolve",
            "cancel",
            "priority",
            "add",
        ],
    )
    parser.add_argument("args", nargs="*")
    ns = parser.parse_args()
    db = open_db(HOME)
    if ns.op == "list":
        print(json.dumps(summary(db)))
        return
    if ns.op == "board":
        print(json.dumps(board(db)))
        return
    if ns.op == "pause":
        # Allow the in-flight step to finish, including its receipt.
        setting(db, "paused", 1)
        return print("paused after current step")
    if ns.op == "history":
        print(
            json.dumps(
                [
                    dict(r)
                    for r in db.execute(
                        "select * from events order by rowid desc limit 30"
                    )
                ]
            )
        )
        return
    with open(HOME / "queue.lock", "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if ns.op == "tick":
                return print("busy")
            raise SystemExit("Worker busy, try again after this step")
        if ns.op == "init":
            db.execute("begin immediate")
            bind(db)
            db.commit()
        elif ns.op == "tick":
            print(worker(db))
        elif ns.op == "schedule":
            schedule(db, json.loads(ns.args[0]))
            print("schedule committed")
        elif ns.op == "remote-stamp":
            print(json.dumps(remote_stamp(db, json.loads(ns.args[0]))))
        elif ns.op == "arm":
            import actions

            key, title, base, x, y, z, yaw, *deps = ns.args
            path = Path(base).resolve()
            need(
                path.parent.name == SESSION
                and path.parent.parent.name == "blueprints"
                and re.fullmatch("HUB-[A-Za-z0-9-]+", path.name),
                "Use an installed project stamp",
            )
            pose = list(map(float, [x, y, z, yaw]))
            need(all(math.isfinite(v) for v in pose), "Invalid pose")
            st = actions.status()
            need(st["session"] == SESSION and not st["paused"], "Game unavailable")
            bp = next(v for v in fetch("getBlueprints") if v["Name"] == path.name)
            cost = {r["ClassName"]: r["Amount"] for r in bp["BlueprintCost"]}
            need(cost and min(cost.values()) > 0, "No native charge")
            add(
                db,
                key,
                title,
                4,
                "stamp",
                {
                    "base": str(path),
                    "sha": digest(base),
                    "pose": pose,
                    "name": path.name,
                    "epoch": st["epoch"],
                    "cost": cost,
                    "expires": time.time() + 300,
                },
                deps,
            )
            print(key, "armed for five minutes")
        else:
            db.execute("begin immediate")
            try:
                manage(db, ns.op, ns.args)
                db.commit()
            except Exception:
                db.rollback()
                raise
            print(ns.op, "accepted")


if __name__ == "__main__":
    main()
