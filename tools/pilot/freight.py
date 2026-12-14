"""Read-only commissioning logger for the L2 push-pull shuttle. No game inputs."""
import argparse
import json
import time
import sys
from http.client import HTTPException
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1] / "planner/runs/l2-live"
TRAIN = "BP_Train_C_2147356243"
STOPS = ["HM-1 Freight", "P1 Aluminum Works"]
PORTS = ["96", "93", "88", "85"]
ENGINE, CAR = "BP_Locomotive_C", "BP_FreightWagon_C"


def fetch(endpoint):
    with urlopen("http://127.0.0.1:8080/get"+endpoint, timeout=5) as stream:
        return json.load(stream)


def goods(container):
    items = {}
    for x in container["Inventory"]:
        items[x["Name"]] = items.get(x["Name"], 0) + x["Amount"]
    return items


def snapshot():
    session = fetch("SessionInfo")
    if session["SessionName"] != "test" or session["IsPaused"]:
        raise RuntimeError("Select the running test world")
    train, = [t for t in fetch("Trains") if t["ID"] == TRAIN]
    if [v["ClassName"] for v in train["Vehicles"]] != [ENGINE, CAR, CAR, ENGINE]:
        raise RuntimeError("Check shuttle coupling")
    stations = {d["Name"]:d for d in fetch("TrainStation")}
    docks = {c["ID"]: c for n in STOPS for c in stations[n]["CargoInventory"]}
    platforms = [docks["Build_TrainDockingStation_C_21471796"+s] for s in PORTS]
    if [p["LoadingMode"] for p in platforms] != ["Loading", "Unloading"]*2:
        raise RuntimeError("Check opposing platform assignments")
    grid, = [g for g in fetch("Power") if 3 in g["AssociatedCircuits"]]
    if any(s["PowerInfo"]["CircuitGroupID"] != grid["CircuitGroupID"] for s in [stations[n] for n in STOPS]+platforms):
        raise RuntimeError("Station feed changed")
    return dict(time=round(time.time(),2), game=session["TotalPlayDuration"], train=TRAIN,
                pos=[round(train["location"][k]/100,1) for k in "xyz"],
                speed=round(train["ForwardSpeed"],2), status=train["Status"],
                stop=train["TrainStation"], docking=train["Docking"], path=train["Path"],
                drive=train["SelfDriving"], derailed=train["Derailed"] or train["PendingDerail"],
                schedule=[s["StationName"] for s in train["TimeTable"]],
                cars=[goods(v) for v in train["Vehicles"][1:3]],
                docks=[goods(p) for p in platforms],
                work=[p["LoadingStatus"] for p in platforms],
                draw=round(grid["PowerConsumed"],1), available=round(grid["PowerCapacity"],1),
                fuse=grid["FuseTriggered"])


def verify(rows):
    """Require an observed load, travel and unload in each direction, in order."""
    out, back = {"Concrete": 226}, {"Screws": 300}
    def near(p, x, y):
        return (p[0]-x)**2+(p[1]-y)**2 < 3**2

    def line(p):
        return -690 < p[1] < 450

    checks = [
        lambda r: r["docks"] == [out, {}, back, {}] and r["cars"] == [{},{}],
        lambda r: near(r["pos"], 1052, -848) and r["docking"] == "TDS_Docked",
        lambda r: line(r["pos"]) and r["speed"] < -5 and r["cars"] == [out,{}] and r["docks"] == [{},{},back,{}],
        lambda r: near(r["pos"], 1312, 584) and r["docking"] == "TDS_Docked" and r["cars"] == [out,{}],
        lambda r: line(r["pos"]) and r["speed"] > 5 and r["cars"] == [{},back] and r["docks"] == [{},{},{},out],
        lambda r: near(r["pos"], 1052, -848) and r["docking"] == "TDS_Docked" and r["cars"] == [{},back],
        lambda r: r["docks"] == [{},back,{},out] and r["cars"] == [{},{}],
    ]
    events = []
    last = None
    gaps = []
    for r in rows:
        if last is not None:
            gap = r["time"]-last["time"]
            if not 0 < gap < 30 or r["game"] < last["game"]:
                raise ValueError("Missing evidence or clock reset")
            if gap > 5:
                gaps.append(round(gap, 1))
        last = r
        if r["train"] != TRAIN or r["derailed"] or r["fuse"] or r["path"] != "PDE_NoError" or r["drive"] != "SDLE_NoError":
            raise ValueError("Check train and grid")
        if r["status"] != "Parked" and r["schedule"] != STOPS:
            raise ValueError("Unexpected route")
        if len(events) < len(checks) and checks[len(events)](r):
            events.append(r["game"])
    if len(events) != len(checks):
        raise ValueError(f"Only {len(events)} of {len(checks)} phases verified")
    return {"samples":len(rows), "long_gaps_s":gaps,"events":events,
            "dock_to_dock_game_s":events[-2]-events[1],
            "min_spare_MW":round(min(r["available"]-r["draw"] for r in rows),1),
            "max_draw_MW":max(r["draw"] for r in rows)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", type=Path)
    parser.add_argument("--verify", nargs="+", type=Path)
    parser.add_argument("--seconds", type=int, default=600)
    args = parser.parse_args()
    if args.verify:
        print(json.dumps(verify([json.loads(line) for path in args.verify for line in path.read_text().splitlines()])))
        return
    if not args.record:
        print(json.dumps(snapshot()))
        return
    until = time.monotonic()+args.seconds
    previous = None
    with args.record.open("x") as out:
        while time.monotonic() < until:
            try:
                row = snapshot()
            except (OSError, HTTPException, json.JSONDecodeError) as error:
                print("Missed FRM sample", time.time(), error, file=sys.stderr, flush=True)
                time.sleep(1)
                continue
            print(json.dumps(row, separators=(",",":")), file=out, flush=True)
            state = [row[k] for k in ("status","docking","stop","cars","docks","drive","path")]
            if state != previous:
                print(row["game"], state, flush=True)
                previous = state
            if row["derailed"] or row["fuse"]:
                raise RuntimeError("Check train and electrification")
            if row["docks"] == [{},{"Screws":300},{},{"Concrete":226}] and row["cars"] == [{},{}]:
                return
            time.sleep(1.8)


if __name__ == "__main__":
    main()
