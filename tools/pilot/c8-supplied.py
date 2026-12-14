"""Compare the W1 supply test with the first C8 cycle on the new setting."""

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
from matplotlib import pyplot as plt

root = Path(__file__).resolve().parents[1] / "planner/runs/c8-accelerator/commission"


def read(key):
    return json.loads((root / (key + ".json")).read_text())


def load(key):
    return [json.loads(s) for s in (root / (key + ".jsonl")).read_text().splitlines()]


def plot():
    duty = read("supplement-duty")
    study = read("supplement-decision")["study"]
    supply = load("boost-trial")
    run = load("supplement-duty")
    assert len(supply) == study["readings"] and supply[-1]["at"] == study["end"]
    assert duty["pass"] and duty["clock"] == 50 and duty["readings"] == len(run)
    assert all(r["c8"]["active"] and abs(r["c8"]["speed"] - 50) < 0.01 for r in run)
    assert abs(max(r["c8"]["mw"] for r in run) - duty["peak"]) < 0.01
    t = [(r["play"] - supply[0]["play"]) / 60 for r in supply]
    seconds = [r["at"] - run[0]["at"] for r in run]
    paper, mint, blue, amber, soft = (
        "#eff6ff",
        "#58e7c6",
        "#72c7ff",
        "#ffd172",
        "#acc2d2",
    )
    fig = plt.figure(figsize=(16, 10), facecolor="#0c1a28")

    def label(x, y, s, color=soft, size=13):
        fig.text(
            x,
            y,
            s,
            color=color,
            fontsize=size,
            weight="bold" if color != soft else "normal",
        )

    def chart(x, y, axis, name, color, series, goal=None):
        a = fig.add_axes([x, y, 0.385, 0.175], facecolor="#152c40")
        a.grid(alpha=0.13)
        for v, c in series:
            a.plot(axis, v, c=c, lw=2.2)
        a.set_xlim(0, axis[-1])
        a.set_ylim(bottom=0, top=max([goal or 0] + [max(v) for v, c in series]) * 1.15)
        a.tick_params(colors=soft, labelsize=10)
        if goal:
            a.axhline(goal, ls="--", color=amber, alpha=0.75)
        label(x, y + 0.195, name, color, 12)

    label(0.055, 0.92, "C8    /    Nuclear Pasta", paper, 27)
    label(0.62, 0.93, "HALF SPEED     /     1 EVERY 4 MIN", mint, 16)
    label(
        0.055,
        0.85,
        f"01    Copper supply    •    {t[-1]:.1f} game min at 42% accelerator speed",
        mint,
        17,
    )
    chart(
        0.07,
        0.595,
        t,
        "INGOTS   /   W1 PICKUPS AND C6 RECEIPTS",
        blue,
        [([r["staged"] for r in supply], blue), ([r["fed"] for r in supply], mint)],
    )
    chart(
        0.55,
        0.595,
        t,
        "POWDER   /   ST-102 PLUS ACCELERATOR INLET",
        mint,
        [
            (
                [
                    r["powder"] + r["c8"]["stock"].get("Copper Powder", 0)
                    for r in supply
                ],
                mint,
            )
        ],
        400,
    )
    label(
        0.07, 0.529, "Blue    W1 to Hamburg          Green    Hamburg to C6", soft, 12
    )
    label(
        0.55, 0.529, "Dips mark 200-unit draws. Dashed line is the reserve.", soft, 12
    )
    label(
        0.055,
        0.447,
        f"02    Accelerator test    •    {duty['end'] - duty['start']:.0f} elapsed seconds at 50%",
        mint,
        17,
    )
    chart(
        0.07,
        0.188,
        seconds,
        "C8 LOAD   /   MW     •     600 MW DESIGN PEAK",
        blue,
        [([r["c8"]["mw"] for r in run], blue)],
        600,
    )
    chart(
        0.55,
        0.188,
        seconds,
        "CIRCUIT 3 SPARE   /   MW     •     150 MW TARGET",
        mint,
        [([r["spare"] for r in run], mint)],
        150,
    )
    label(
        0.063,
        0.091,
        f"Peak   {duty['peak']:.1f} MW        /        Minimum spare   {duty['minimumSpare']:.0f} MW        /        Battery low   {duty['minimumCharge']:.0f}%        /        {len(run)} readings",
        paper,
        15,
    )
    label(
        0.063,
        0.04,
        "T2 rockets ran throughout the test. Return to 40% for local copper alone. The two charts in each row share a time axis.",
        soft,
        12,
    )
    fig.savefig(root / "C8-supplied.png", dpi=125)
    plt.close(fig)


if __name__ == "__main__":
    plot()
