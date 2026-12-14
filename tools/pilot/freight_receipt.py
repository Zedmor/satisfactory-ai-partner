"""Replay observed L2 transfers without issuing game commands."""
import json
from freight import TRAIN, STOPS, ROOT

CU = "Copper Ingot"
AL = {"casings": "Aluminum Casing", "sheets": "Alclad Aluminum Sheet"}


def docked(row, station):
    x, y = ((1052, -848), (1312, 584))[station]
    return (row["docking"] == "TDS_Docked" and
            abs(row["pos"][0]-x) < 3 and abs(row["pos"][1]-y) < 3)


def continuous(prev, row):
    return 0 < row["time"]-prev["time"] < 25 and 0 <= row["game"]-prev["game"] < 25


def validate(rows):
    for i, row in enumerate(rows):
        if i:
            prev = rows[i-1]
            if not continuous(prev, row):
                raise ValueError("Unobserved interval or save reload")
        if (row["train"] != TRAIN or row["derailed"] or row["fuse"] or
                row["path"] != "PDE_NoError" or row["drive"] != "SDLE_NoError"):
            raise ValueError("Service fault")
        if row["status"] != "Parked" and row["schedule"] != STOPS:
            raise ValueError("Wrong service")
        allowed = [{CU}, set(AL.values())]
        if len(row["docks"]) != 4 or len(row["cars"]) != 2:
            raise ValueError("Check consist")
        for slots, legal in zip(row["docks"]+row["cars"], allowed+allowed[::-1]+allowed):
            if set(slots)-legal or any(q <= 0 for q in slots.values()):
                raise ValueError("Mixed or invalid cargo")


def trips(rows, car, receiver=()):
    """Require the actual load, line run, destination stop and unload."""
    load = None
    events = []
    for prev, row in zip(rows, rows[1:]):
        before, after = prev["cars"][car], row["cars"][car]
        if not before and after:
            if (not docked(prev, car) or prev["docks"][car*2] != after or
                    row["status"] != "Self-Driving"):
                raise ValueError("Unverified load at "+str(row["game"]))
            load = {"game": row["game"], "cargo": after}
            moved = False
        elif before and after != before:
            if not load or after or not moved or not docked(prev, 1-car):
                raise ValueError("Unverified unload at "+str(row["game"]))
            received = row["docks"][3-2*car]
            # A small first load can clear a Mk.4 platform between polls.
            # Only accept a matching in-flight count on the saved receiving
            # chain, within 30 s of discharge and before that belt drains.
            if not all(received.get(k, 0) > 0 for k in before):
                on_belt = not car and any(
                    0 <= tap["time"] - row["time"] <= 30 and
                    tap["chain"] == "FGConveyorChainActor_2147082905" and tap["count"] == 213 and
                    min(tap["lead"], tap["tail"]) >= 0 and
                    (tap["tail"]-tap["lead"]) % tap["count"] + 1 == before[CU]
                    for tap in receiver)
                if on_belt:
                    load["receipt"] = "P1 receiving conveyor"
                else:
                    raise ValueError("Missing platform receipt")
            events.append({**load, "unloaded": row["game"]})
            load = None
        if load and -700 < row["pos"][1] < 440 and row["speed"]*(2*car-1) > 1:
            moved = True
    return events


def verify(rows, receiver=()):
    if not rows:
        raise ValueError("No evidence")
    validate(rows)
    inbound, returns = trips(rows, 0, receiver), trips(rows, 1)
    last = rows[-1]
    if not returns:
        raise ValueError("No unloaded return")
    first = returns[0]
    sorted_at = next((r["game"] for r in rows if r["game"] > first["unloaded"] and
                      all(r["hm"][k]-rows[0]["hm"][k] >= first["cargo"][name] > 0
                          for k, name in AL.items())), None)
    result = dict(samples=len(rows), through=last["game"], firstLoadCoveredInBins=sorted_at,
                  hmReceived={k:last["hm"][k]-rows[0]["hm"][k] for k in AL},
                  minimumSpareMW=min(r["reserve"] for r in rows),
                  toHamburg=returns, toWorks=inbound, copperVerified=False)
    # Exclude the startup fill. A positive rise in the assembler after an
    # observed unloading verifies the receiver. Count completed trips only.
    if not inbound:
        return result
    def at_sheet(row):
        return row["machines"]["sheet"]["in"].get(CU, 0)
    since = [r for r in rows if r["game"] >= inbound[0]["unloaded"]]
    floor = at_sheet(since[0])
    for r in since[1:]:
        floor = min(floor, at_sheet(r))
        if at_sheet(r) > floor:
            result["sheetRestocked"] = r["game"]
            break
    # For sustained capacity exclude the priming load. Use the whole interval
    # between discharge events, including the return trips and dwell times.
    if len(inbound) >= 3:
        elapsed = inbound[-1]["unloaded"]-inbound[0]["unloaded"]
        units = sum(t["cargo"][CU] for t in inbound[1:])
        result.update(copperSeconds=elapsed, copperUnits=units,
                      copperPerPlayMinute=round(60*units/elapsed, 2))
        result["copperVerified"] = bool(sorted_at and "sheetRestocked" in result and
                                        elapsed >= 300 and units*60 >= elapsed*10)
    return result


def windows(rows):
    """Skip partial journeys at a restart. Never carry a rate across a blind interval."""
    segments = []
    for row in rows:
        if not segments or not continuous(segments[-1][-1], row):
            segments.append([])
        segments[-1].append(row)
    for segment in segments:
        validate(segment)
        start = next((i for i, r in enumerate(segment) if r["cars"] == [{}, {}]), len(segment))
        yield segment[start:]


if __name__ == "__main__":
    rows = [json.loads(r) for r in (ROOT/"freight-flow.jsonl").read_text().splitlines()]
    parts = list(windows(rows))
    taps = ROOT/"cu-receiver.jsonl"
    receipt = verify(parts[-1], [json.loads(r) for r in taps.read_text().splitlines()] if taps.exists() else [])
    receipt.update(since=parts[-1][0]["game"], skippedWindows=len(parts)-1)
    (ROOT/"freight-receipt.json").write_text(json.dumps(receipt, indent=2)+"\n")
    print({k:len(v) if isinstance(v,list) else v for k,v in receipt.items()})
