"""Offline comparison from the Dec 13 15:54:52 save. No requests to the game."""

from collections import defaultdict
from itertools import product
from math import ceil

import foreman as f


def run(paired=True, *, rate=3, tick=30, delay=0, boost=False):
    """Game seconds to the rocket dispatch bin. Other ingredients available.

    At the save boundary 110 rockets were already made, two on the output
    belt. There were nine unconsumed motors (six in T2, two on the inlet and
    one on the outlet). The remaining 131 T1 cycles require 524 coolers,
    including 98 in T1 and 26 queued on the belt. T2 had 70 of its last 420.
    Model the next ingredient draw at the end of the observed cycle.
    """
    issued = {k: spec[3] for k, spec in f.P4_LANES.items()}
    issued.update(T1cool=520, T2cool=100)
    ledger = {"cursor": 0, "issued": issued}
    code = "Desc_CoolingSystem_C"

    def cargo(q):
        return [{"ClassName": code, "Amount": q}] if q else []

    devices = {
        "Build_ManufacturerMk1_C_2147442669": {
            "Recipe": "Turbo Motor",
            "ManuSpeed": 32,
        },
        "Build_ManufacturerMk1_C_2147123396": {
            "Recipe": "Thermal Propulsion Rocket",
            "ManuSpeed": 60,
        },
        "Build_Blender_C_2145915192": {
            "Recipe": "Cooling System",
            "ManuSpeed": 50,
            "IsProducing": True,
        },
    }
    bins = {}
    names = ["T1cool", "T2cool"]
    stock = [124, 70, 8, 0]  # T1 cooling, T2 cooling, motor inlet and dispatch
    clearing = [0, 0]
    due = [99, 157]
    in_flight = defaultdict(list)
    in_flight[160].append((3, 1))
    output = 0
    source = 128
    previous = 0
    manifest = []
    for t in range(1, 60 * 420):
        # Optional 220-minute trial from 16:00:43, first output after belt fill.
        extra = max(0, min(220 * 60, t - 350 - 150)) * 0.3 if boost else 0
        made = int((t * rate + extra) / 60)
        source += made - previous
        previous = made
        for slot, n in in_flight.pop(t, ()):
            stock[slot] += n
        if t >= due[0] and stock[0] >= 4:
            stock[0] -= 4
            due[0] = t + 100
            in_flight[t + 150 + delay].append((3, 1))
        if t >= due[1] and stock[1] >= 6 and stock[2] >= 2:
            stock[1] -= 6
            stock[2] -= 2
            due[1] = t + 200
            output += 2
            if output == 140:
                assert not any(stock) and not in_flight
                assert all(issued[k] == f.P4_LANES[k][3] for k in names)
                return round((t + 150 + delay) / 60, 1), manifest
        if t % tick:
            continue
        # The worker moves only one lot per tick. Motor pairs go first.
        if stock[3] >= 2:
            stock[3] -= 2
            in_flight[t + 185 + delay].append((2, 2))
            continue
        if source < 140:
            continue
        if paired:
            for i, m in enumerate(list(devices.values())[:2]):
                m["InputInventory"] = cargo(min(100, stock[i]))
                _, src, dst, *_ = f.P4_LANES[names[i]]
                bins[f"Build_StorageContainerMk2_C_{src}"] = cargo(source)
                bins[f"Build_StorageContainerMk2_C_{dst}"] = cargo(
                    max(0, clearing[i] - t)
                )
            req = next(f.lot_options(ledger, bins, devices), None)
            if not req:
                continue
            lane = names.index(req["route"])
            qty = req["quantity"]
        else:
            # Prior policy deferred T1 only if its machine could cover the
            # wait until 210 in stock, plus ten minutes of motor production.
            defer = (
                issued["T2cool"] < 450
                and t >= clearing[1]
                and source < 250
                and stock[1] <= 84
                and min(100, stock[0])
                >= 4 * ceil(max(0, 210 - source) * 0.6 / 2.88) + 24
            )
            if not defer and issued["T1cool"] < 920 and t >= clearing[0]:
                lane, qty = 0, 40
            elif source >= 210 and issued["T2cool"] < 450 and t >= clearing[1]:
                lane, qty = 1, 50
            else:
                continue
        k = names[lane]
        assert t >= clearing[lane]
        assert source - qty >= f.P4_LANES[k][4]
        source -= qty
        issued[k] += qty
        ledger["cursor"] = (list(f.P4_LANES).index(k) + 1) % len(f.P4_LANES)
        manifest.append((t, k, qty, source))
        clearing[lane] = t + qty
        # 107.71 and 99.71 metres on the respective Mk.1 routes.
        for i in range(qty):
            in_flight[t + [135, 125][lane] + i + delay].append((lane, 1))
    raise ValueError("Unfinished dispatch")


if __name__ == "__main__":
    for rate, tick, delay in product((2.88, 3, 3.25), (30, 45, 60), (0, 60)):
        current, prior = [
            run(policy, rate=rate, tick=tick, delay=delay)[0]
            for policy in (True, False)
        ]
        assert current < prior
        print(rate, tick, delay, prior, current)
    print("With temporary N3 rate", run(boost=True)[0])
