"""Measure shared dispatch lanes and plot the field test. No control requests."""

import argparse
import itertools
import json
import time
from pathlib import Path

import foreman as f

lanes = ["T1radio", "C7radio", "T1cool", "T2cool"]


def observe(db):
    fetch = f.fetch
    state = dict(
        db.execute(
            "select key,v from settings where key in ('phase4_lots','worker','heartbeat')"
        )
    )
    ld = json.loads(state["phase4_lots"])
    f.need(
        not ld.get("pending")
        and time.time() - int(state["heartbeat"]) < 110
        and not f.paused(db),
        "Check freight worker",
    )
    game = fetch("getSessionInfo")
    f.need(
        game["SessionName"] == f.SESSION
        and not game["IsPaused"]
        and game["TotalPlayDuration"] >= ld["play"],
        "Check session and save clock",
    )
    (grid,) = [i for i in fetch("getPower") if i["AssociatedCircuits"] == [3]]
    ms = {m["ID"]: m for m in fetch("getFactory")}
    bins = {m["ID"]: m["Inventory"] for m in fetch("getStorageInv")}

    def amounts(site, product):
        (m,) = [v for k, v in ms.items() if k.endswith(site)]
        f.need(
            m["Recipe"] == product and m["PowerInfo"]["CircuitID"] == 3,
            "Check " + product,
        )
        return {
            "active": m["IsProducing"],
            "rate": m["production"][0]["CurrentProd"],
            "inputs": {i["Name"]: round(i["Amount"], 2) for i in m["InputInventory"]},
        }

    row = {
        "play": game["TotalPlayDuration"],
        "at": time.time(),
        "issued": {k: ld["issued"][k] for k in lanes},
        "stock": {},
        "worker": state["worker"],
        "spare": round(grid["PowerCapacity"] - grid["PowerConsumed"], 1),
        "battery": grid["BatteryPercent"],
        "delivery": {
            p["Name"]: p["TotalCost"] - p["RemainingCost"]
            for p in fetch("getSpaceElevator")[0]["CurrentPhase"]
        },
    }
    for key in lanes:
        row["stock"][key] = [
            sum(i["Amount"] for i in bins["Build_StorageContainerMk2_C_" + str(a)])
            for a in f.P4_LANES[key][1:3]
        ]
    for n, site, recipe in [
        ("T1", "2147442669", "Turbo Motor"),
        ("C7", "2146979627", "Pressure Conversion Cube"),
        ("T2", "2147123396", "Thermal Propulsion Rocket"),
        ("C8", "2146913520", "Nuclear Pasta"),
        ("N3", "2145915192", "Cooling System"),
    ]:
        row[n] = amounts(site, recipe)
    row["powder"] = f.powder_reserve(fetch, row["C8"]["inputs"]["Copper Powder"])
    row["coolhold"] = f.reserve_rocket_cooling(ld, bins, ms)
    row["radiohold"] = f.reserve_cube_radios(ld, bins, ms)
    if (
        db.execute("select v from settings where key='phase4_lots'").fetchone()[0]
        == state["phase4_lots"]
    ):
        return row


def render(rows, output):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    start, end = rows[0], rows[-1]
    for a, b in itertools.pairwise(rows):
        f.need(
            0 < b["play"] - a["play"] < 45 and 0 < b["at"] - a["at"] < 50,
            "Check interval",
        )
        f.need(
            all(b["issued"][key] >= a["issued"][key] for key in lanes),
            "Check issue ledger",
        )
    t = [(r["play"] - start["play"]) / 60 for r in rows]
    f.need(len(t) > 2 and t[-1] > 1, "Collect a longer sample")

    def issued(lane):
        return end["issued"][lane] - start["issued"][lane]

    def duty(zone):
        return sum(r[zone]["active"] for r in rows)

    mint, sky, soft, amber = "#60ebcb", "#70caff", "#b6cbdc", "#ffce78"
    fig = plt.figure(figsize=(16, 9), facecolor="#0b1926")

    def label(x, y, s, color=soft, n=13):
        fig.text(
            x,
            y,
            s,
            color=color,
            fontsize=n,
            weight="bold" if color != soft else "normal",
        )

    label(0.055, 0.91, "Phase 4   /   Shared dispatch", mint, 26)
    label(0.70, 0.92, f"{t[-1]:.1f} min     /     {len(rows)} readings", amber, 16)
    label(
        0.055,
        0.844,
        f"Radio Control Units issued    •    C7   {issued('C7radio')}      T1   {issued('T1radio')}",
        sky,
        15,
    )
    label(
        0.52,
        0.844,
        f"Cooling Systems issued    •    T2   {issued('T2cool')}      T1   {issued('T1cool')}",
        mint,
        15,
    )
    for i, (title, lane, site, item, target) in enumerate(
        [
            ("R1    /    Source stock", "C7radio", "C7", "Radio Control Unit", 70),
            ("N3    /    Source stock", "T2cool", "T2", "Cooling System", 210),
            (
                "C7    /    Cube assembler inlet",
                "C7radio",
                "C7",
                "Radio Control Unit",
                None,
            ),
            (
                "T2    /    Rocket manufacturer inlet",
                "T2cool",
                "T2",
                "Cooling System",
                None,
            ),
        ]
    ):
        x = 0.065 + 0.468 * (i % 2)
        y = 0.537 - 0.32 * (i // 2)
        ax = fig.add_axes([x, y, 0.395, 0.205], facecolor="#152e41")
        color = mint if i % 2 else sky
        values = [
            r["stock"][lane][0] if target else r[site]["inputs"].get(item, 0)
            for r in rows
        ]
        ax.step(t, values, where="post", lw=2.4, color=color)
        if target:
            ax.axhline(target, ls="--", color=amber, alpha=0.9)
            title += f"     •     dispatch at {target}"
        else:
            for j, r in enumerate(rows[:-1]):
                if not r[site]["active"]:
                    ax.axvspan(t[j], t[j + 1], color=amber, alpha=0.24, linewidth=0)
        ax.set_ylim(0, max(max(values), target or 1) * 1.13)
        ax.set_xlim(0, t[-1])
        ax.grid(alpha=0.12)
        ax.tick_params(colors=soft, labelsize=10)
        label(x, y + 0.227, title, color, 13)
    label(
        0.055,
        0.115,
        "Active samples     /     "
        + "     •     ".join(
            f"{k}   {duty(k)}/{len(rows)}" for k in ("C7", "T1", "T2", "N3", "C8")
        ),
        "#eef6fa",
        15,
    )
    label(
        0.055,
        0.055,
        "Time in game minutes. Dashed lines show dispatch thresholds. Shading marks idle readings. Parts on belts are excluded.",
    )
    fig.savefig(output, dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trace", type=Path, required=True)
    parser.add_argument("--collect", type=int)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.collect is not None:
        f.need(5 <= args.collect <= 250, "Check sample count")
        db = f.open_db(f.HOME)
        with args.trace.open("x") as out:
            for i in range(args.collect):
                if i:
                    time.sleep(18)
                row = observe(db)
                if row:
                    print(json.dumps(row), file=out, flush=True)
    render([json.loads(s) for s in args.trace.read_text().splitlines()], args.output)
