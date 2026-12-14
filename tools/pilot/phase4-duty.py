"""Plot the Circuit 3 reserve study from the local N2 campaign trace."""

import argparse
import itertools
import json
import time
import urllib.error
from pathlib import Path

import matplotlib
from foreman import fetch, need

matplotlib.use("Agg")
from matplotlib import pyplot as plt

RUNS = Path(__file__).resolve().parents[1] / "planner/runs"
TARGET = RUNS / "g5/commission/Main-reserve.png"
GEO = {
    "2146744004": 200,
    "2146740709": 200,
    "2146730457": 200,
    "2146540997": 200,
    "2146539137": 100,
}


def sample():
    game = fetch("getSessionInfo")
    need(game["SessionName"] == "test" and not game["IsPaused"], "Check session")
    (grid,) = [g for g in fetch("getPower") if g["AssociatedCircuits"] == [3]]
    units = {m["ID"]: m for m in fetch("getFactory")}
    row = {"play": game["TotalPlayDuration"], "at": time.time(), "grid": grid}
    for zone, key, product in [
        ("t2", "Build_ManufacturerMk1_C_2147123396", "Thermal Propulsion Rocket"),
        ("c8", "Build_HadronCollider_C_2146913520", "Nuclear Pasta"),
    ]:
        m = units[key]
        need(
            m["Recipe"] == product and m["PowerInfo"]["CircuitID"] == 3, "Check " + zone
        )
        if zone == "c8":
            speed = m["ManuSpeed"]
            peak = (
                480
                if abs(speed - 42) < 0.01
                else 600
                if abs(speed - 50) < 0.01
                else None
            )
            need(
                peak is not None and 0 < m["PowerInfo"]["MaxPowerConsumed"] <= peak,
                "Check C8 clock",
            )
            row["accelerator_limit"] = peak
        row[zone] = {"prod": m["IsProducing"], "mw": m["PowerInfo"]["PowerConsumed"]}
    row["generators"] = {
        g["ID"]: {
            "mw": g["ProductionCapacity"],
            "ready": g["CanStart"],
            "input": {i["Name"]: i.get("Amount", 0) for i in g["FuelInventory"]},
        }
        for g in fetch("getGenerators")
        if g["PowerInfo"]["CircuitID"] == 3
    }
    return row


def measure():
    """Retry only transient read failures. Discard a partial set of readings."""
    for attempt in range(3):
        try:
            return sample()
        except (TimeoutError, ConnectionError, urllib.error.URLError):
            if attempt == 2:
                raise
            time.sleep(2)


def totals(rows):
    actual, supply, load, base, other = [], [], [], [], []
    for r in rows:
        g = r["grid"]
        assert g["AssociatedCircuits"] == [3]
        assert r.get("epoch") == rows[0].get("epoch")
        gens = {
            name[-10:]: v for name, v in r["generators"].items() if "GeoThermal" in name
        }
        assert gens.keys() == GEO.keys() and all(v["ready"] for v in gens.values())
        supply.append(g["PowerCapacity"])
        load.append(g["PowerConsumed"])
        actual.append(supply[-1] - load[-1])
        base.append(supply[-1] - sum(v["mw"] for v in gens.values()))
        other.append(load[-1] - r["c8"]["mw"])
    # Combine distinct worst observations. This is a sensitivity test,
    # not a guarantee against fuel outages or growth in other demand.
    # Legacy 42% traces predate the 50% trial and used a 480 MW allowance.
    peak = max(r.get("accelerator_limit", 480) for r in rows)
    need(
        peak in (480, 600)
        and all(0 <= r["c8"]["mw"] <= r.get("accelerator_limit", 480) for r in rows),
        "Check accelerator peak",
    )
    stressed = min(base) + sum(GEO.values()) - max(other) - peak
    return supply, load, actual, base, stressed


def qualify(rows):
    """Check the existing Phase 4 operating point separately from expansion."""
    need(len(rows) >= 2, "No study")
    _, _, margins, base, stress = totals(rows)
    duration = rows[-1]["play"] - rows[0]["play"]
    need(duration >= 1800, "Collect at least 30 game minutes")
    need(
        all(
            0 < b["play"] - a["play"] <= 20 and 0 < b["at"] - a["at"] <= 25
            for a, b in itertools.pairwise(rows)
        ),
        "Discontinuous readings",
    )
    units = {
        k
        for k in rows[0]["generators"]
        if k.startswith(("Build_GeneratorCoal_", "Build_GeneratorFuel_"))
    }
    need(len(units) == 22, "Review changed generator fleet")
    minimum = {}
    for r in rows:
        grid = r["grid"]
        need(
            not grid["FuseTriggered"]
            and grid["BatteryOutput"] == 0
            and grid["BatteryPercent"] >= 99.9,
            "Battery support or trip",
        )
        need(r["c8"]["prod"] and r["accelerator_limit"] == 600, "C8 duty changed")
        need(r["generators"].keys() == rows[0]["generators"].keys(), "Grid changed")
        for key in units:
            g = r["generators"][key]
            materials = g["input"]
            expected = (
                ({"Fuel"},)
                if "GeneratorFuel" in key
                else ({"Coal", "Water"}, {"Petroleum Coke", "Water"})
            )
            need(
                g["ready"] and g["mw"] > 0 and set(materials) in expected,
                "Check power plant or fuel route",
            )
            for name, value in materials.items():
                need(value > 0, "Empty generator input")
                minimum[name] = min(minimum.get(name, value), value)
    need(
        any(r["t2"]["prod"] for r in rows) and max(r["c8"]["mw"] for r in rows) >= 570,
        "Missing production peak",
    )
    need(min(margins) > 0 and stress > 0, "Insufficient reserve")
    floor = min(base) + sum(GEO.values())
    demand = floor - stress
    return {
        "seconds": duration,
        "samples": len(rows),
        "fuelMin": minimum,
        "minimumObservedMW": min(margins),
        "lowSupplyMW": floor,
        "peakDemandMW": demand,
        "stressSpareMW": stress,
        "additionalFor20PercentMW": max(0, 1.2 * demand - floor),
    }


def draw(rows, output):
    capacity, load, spare, base, stress = totals(rows)
    mins = [(r["play"] - rows[0]["play"]) / 60 for r in rows]
    gaps = [(b - a) * 60 for a, b in itertools.pairwise(mins)]
    assert min(gaps) > 0
    batt = min(r["grid"]["BatteryPercent"] for r in rows)
    discharge = max(r["grid"]["BatteryOutput"] for r in rows)
    trips = sum(r["grid"]["FuseTriggered"] for r in rows)
    print(
        len(rows),
        "samples",
        round(mins[-1] * 60),
        "seconds, gap",
        round(max(gaps)),
        "battery",
        batt,
        discharge,
        "trips",
        trips,
    )
    print(
        "Minimum spare, minimum non-geothermal, combined stress",
        min(spare),
        min(base),
        stress,
    )
    print(
        "Active C8, T2",
        sum(r["c8"]["prod"] for r in rows),
        sum(r["t2"]["prod"] for r in rows),
    )
    paper, muted, teal, gold = "#eff6fd", "#afc6da", "#69e0c2", "#ffb545"
    bg = "#101c29"
    fig, axes = plt.subplots(
        2,
        1,
        figsize=(13.2, 8.2),
        facecolor=bg,
        sharex=True,
        gridspec_kw={"height_ratios": [1.7, 1]},
    )
    fig.subplots_adjust(left=0.097, right=0.945, top=0.78, bottom=0.209, hspace=0.35)
    fig.text(
        0.06,
        0.914,
        "Circuit 3    /    Main grid under production load",
        color=paper,
        fontsize=25,
        weight="bold",
    )
    fig.text(
        0.06,
        0.858,
        f"{len(rows)} readings over {mins[-1]:.1f} game minutes     •     Longest sample interval {max(gaps):.0f} s     •     Minimum battery {batt:.0f}%",
        color=muted,
        fontsize=15,
    )
    for ax in axes:
        ax.spines[:].set_visible(False)
        ax.set_facecolor(bg)
        ax.tick_params(axis="both", labelsize=13, length=0, pad=8, colors=muted)
        ax.grid(axis="y", color="#334659")
        ax.set_ylabel("MW", color=muted, fontsize=14)
        ax.set_xlim(0, mins[-1])
    a, b = axes
    a.set_title(
        "Available capacity", loc="left", color=teal, fontsize=16, weight="bold", pad=8
    )
    a.set_title(
        "Factory demand", loc="right", color=gold, fontsize=16, weight="bold", pad=8
    )
    a.fill_between(mins, capacity, load, color=teal, alpha=0.1)
    a.plot(mins, capacity, ".-", color=teal, lw=2.4)
    a.plot(mins, load, ".-", color=gold, lw=2.4)
    b.set_title(
        "Headroom after demand",
        loc="left",
        color=paper,
        fontsize=16,
        weight="bold",
        pad=7,
    )
    b.set_title(
        f"Minimum observed   {min(spare):,.0f} MW",
        loc="right",
        color=teal,
        fontsize=16,
        weight="bold",
        pad=7,
    )
    b.plot(mins, spare, ".-", color=teal, lw=2)
    b.set_ylim(bottom=min(0, min(spare)))
    b.set_xlabel("Elapsed game minutes", color=muted, fontsize=14)
    fig.text(
        0.06,
        0.073,
        f"Combined stress case    {stress:+,.0f} MW",
        color=gold,
        fontsize=18,
        weight="bold",
    )
    fig.text(
        0.06,
        0.03,
        f"Low non-geothermal supply plus 900 MW geothermal, against peak other demand plus {max(r.get('accelerator_limit', 480) for r in rows)} MW at C8.",
        color=muted,
        fontsize=13,
    )
    fig.savefig(output, dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--trace", type=Path, default=RUNS / "n2/commission/after-e1.jsonl"
    )
    parser.add_argument(
        "--collect",
        type=int,
        metavar="SAMPLES",
        help="Create an unused trace before plotting",
    )
    parser.add_argument("--output", type=Path, default=TARGET)
    parser.add_argument(
        "--qualify", action="store_true", help="Check the Phase 4 closeout run"
    )
    args = parser.parse_args()
    if args.collect is not None:
        need(2 <= args.collect <= 360, "Use 2 to 360 samples")
        with args.trace.open("x") as stream:
            for i in range(args.collect):
                if i:
                    time.sleep(10)
                print(json.dumps(measure()), file=stream, flush=True)
    rows = [json.loads(s) for s in args.trace.read_text().splitlines()]
    if args.qualify:
        print(json.dumps(qualify(rows), indent=2))
    draw(rows, args.output)
