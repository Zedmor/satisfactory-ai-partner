"""Read-only field check for the six coke generators and three HUB lake units."""

import argparse
import itertools
import json
import time
from pathlib import Path
from statistics import mean

from foreman import fetch, need

ROOT = Path(__file__).resolve().parents[1] / "planner/runs/phase4/closeout"
TARGETS = {
    "2146897505": 1,
    "2146839641": 1,
    "2147180107": 14 / 15,
    "2147448523": 14 / 15,
    "2146889091": 7 / 15,
    "2147401457": 7 / 15,
    "2147126236": 1,
    "2147425464": 1,
    "2147268675": 2 / 3,
}
COKE = list(TARGETS)[:6]


def sample():
    rows = {}
    for g in fetch("getGenerators"):
        key = g["ID"][-10:]
        if key not in TARGETS:
            continue
        need(
            key not in rows
            and g["ID"] == "Build_GeneratorCoal_C_" + key
            and g["PowerInfo"]["CircuitID"] == 3
            and not g["PowerInfo"]["FuseTriggered"]
            and not g["IsPaused"]
            and g["DefaultProductionCapacity"] == 75,
            "Check HUB generators",
        )
        water = g["Supplement"]
        fuel = "Petroleum Coke" if key in COKE else "Coal"
        need(
            water["Name"] == "Water"
            and all(v["Name"] in (fuel, "Water") for v in g["FuelInventory"]),
            "Check fuel type",
        )
        rows[key] = [
            round(g["CurrentPotential"], 3),
            round(water["CurrentConsumed"], 2),
            round(water["Amount"], 2),
            sum(i["Amount"] for i in g["FuelInventory"] if i["Name"] == fuel),
            g["CanStart"],
            round(g["FuelAmount"], 3),
        ]
    need(rows.keys() == TARGETS.keys(), "Missing generator")
    return rows


def summarize(records, clocks):
    need(len(records) > 1, "Need multiple readings")
    times = [at - records[0][0] for at, _ in records]
    need(
        all(0 < y - x <= 5 for x, y in itertools.pairwise(times)),
        "Check measurement gaps",
    )
    active = dict.fromkeys(TARGETS, 0)
    supply = []
    for _, state in records:
        need(state.keys() == TARGETS.keys(), "Check all nine units")
        total = 0
        for k, (pct, flow, water, solid, ready, remaining) in state.items():
            need(abs(pct / 100 - clocks[k]) < 0.0001, "Clock mismatch at " + k)
            need(
                0 <= water <= 50.01
                and solid >= 0
                and 0 <= remaining <= 1.001
                and flow >= 0,
                "Check inventory",
            )
            if flow > 0:
                need(abs(flow - 0.45 * pct) < 0.02, "Check water flow")
                active[k] += 1
                total += 75 * clocks[k]
        supply.append(total)
    return {"times": times, "active": active, "mw": supply}


def plot(baseline, current, path):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    before = summarize(baseline, dict.fromkeys(TARGETS, 1))
    after = summarize(current, TARGETS)
    bg = "#101c29"
    paper = "#f2f7fc"
    gold = "#ffbd61"
    teal = "#65e4c4"
    muted = "#bed1e1"
    fig, axes = plt.subplots(1, 2, figsize=(15, 8), facecolor=bg)
    fig.subplots_adjust(left=0.075, right=0.965, top=0.72, bottom=0.31, wspace=0.19)
    fig.text(
        0.06,
        0.90,
        "HUB power    /    Matching fuel and water supply",
        color=paper,
        size=26,
        weight="bold",
    )
    fig.text(
        0.06,
        0.83,
        "Six petroleum coke generators and three coal generators on the main grid",
        color=muted,
        size=17,
    )
    for a, q, k, color in zip(
        axes,
        [before, after],
        ["Original settings", "Balanced settings"],
        [gold, teal],
        strict=True,
    ):
        y = q["mw"]
        t = q["times"]
        a.set_facecolor(bg)
        a.spines[:].set_visible(False)
        a.set(xlim=(0, t[-1]), ylim=(350, 705))
        a.grid(axis="y", color="#304656")
        a.tick_params(colors=muted, labelsize=13, length=0, pad=7)
        a.step(t, y, where="post", color=color, lw=2)
        a.set_title(
            k + "   /   " + str(len(y)) + " readings",
            loc="left",
            pad=12,
            color=color,
            fontsize=16,
            weight="bold",
        )
        a.set_xlabel("Elapsed seconds", color=muted, size=13, labelpad=8)
        a.set_ylabel("MW", color=muted, size=13)
        a.text(
            0,
            -0.37,
            f"Low {min(y):,.0f}     Mean {mean(y):,.1f}     High {max(y):,.0f} MW",
            transform=a.transAxes,
            color=color,
            size=16,
            weight="bold",
        )
        print(k, round(t[-1]), "s", min(y), round(mean(y), 2), max(y), q["active"])
    fig.text(
        0.06,
        0.080,
        "Estimated output uses reported clock settings and water consumption at each reading.",
        size=14,
        color=paper,
    )
    fig.text(
        0.06,
        0.034,
        "Supply targets are 120 coke/min on the first branch and 120 m³/min of water on the lake branch.",
        size=13,
        color=muted,
    )
    fig.savefig(path, dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", type=int)
    parser.add_argument(
        "--baseline",
        action="store_true",
        help="Record the original 100 percent settings in --before",
    )
    parser.add_argument("--trace", type=Path, default=ROOT / "coal-after.jsonl")
    parser.add_argument("--before", type=Path, default=ROOT / "coal-before.jsonl")
    parser.add_argument("--output", type=Path, default=ROOT / "HUB-power.png")
    args = parser.parse_args()

    def load(path):
        return [json.loads(line) for line in path.read_text().splitlines()]

    if args.baseline and args.collect is None:
        parser.error("--baseline needs --collect")
    if args.collect is not None:
        need(2 <= args.collect <= 600, "Expected 2 to 600 samples")
        trace = args.before if args.baseline else args.trace
        trace.parent.mkdir(parents=True, exist_ok=True)
        with trace.open("x") as out:
            for i in range(args.collect):
                if i:
                    time.sleep(1.23)
                print(json.dumps([time.time(), sample()]), file=out, flush=True)
    if args.baseline:
        summarize(load(args.before), dict.fromkeys(TARGETS, 1))
    else:
        plot(load(args.before), load(args.trace), args.output)
