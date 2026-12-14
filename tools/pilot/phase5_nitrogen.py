"""Check N2 and N3 in one world and issue a process sheet from consecutive readings."""

import argparse
import json
import time
from itertools import pairwise
from pathlib import Path

import foreman as f
import nitrogen_shift as n

ROOT = Path(__file__).resolve().parents[1] / "planner/runs/phase5"


def sample():
    import actions

    api = f.api_cache()
    state = actions.status()
    f.need(
        state["session"] == f.SESSION and not state["paused"] and f.phase5_active(api),
        "Check active campaign",
    )
    r = n.observe(api)
    m = {x["ID"]: x for x in api("getFactory")}
    extractors = {x["ID"]: x for x in api("getExtractor")}
    stores = {x["ID"]: x for x in api("getStorageInv")}

    def read(op, **kw):
        return actions.call(
            "warehouse", session=f.SESSION, expected_epoch=state["epoch"], op=op, **kw
        )

    c = read("construction", command="status")
    f.need(
        c["version"] == 22
        and not any(c.get(k) for k in ("n2Fault", "fault", "n3Fault")),
        "Check delivery worker",
    )
    r.update(
        epoch=state["epoch"],
        worker=c.get("checks", {}).get("n2"),
        n2clock=read("nitrogen_shift", unit="frames"),
        inputs={x["Name"]: x["Amount"] for x in m[n.N2]["InputInventory"]},
        n2active=m[n.N2]["IsProducing"],
        n3active=m[n.N3]["IsProducing"],
        hframe=c.get("n2Frames", {}).get("time"),
        casing=c.get("n2Delivery", {}).get("time"),
    )
    for tag, s, key in [
        ("N2", 2146934603, "Fused Modular Frame"),
        ("N3", 2145915062, "Cooling System"),
        ("feed", 2146934710, "Aluminum Casing"),
        ("store", 2147267656, "Aluminum Casing"),
        ("R1", 2146645565, "Radio Control Unit"),
    ]:
        items = stores["Build_StorageContainerMk2_C_" + str(s)]["Inventory"]
        f.need(all(i["Name"] == key for i in items), "Check " + tag + " inventory")
        r[tag] = sum(i["Amount"] for i in items)
    for i, s in ((40, 2147262596), (42, 2147260805)):
        (a,) = extractors["Build_FrackingExtractor_C_" + str(s)]["production"]
        f.need(
            a["Name"] == "Nitrogen Gas" and a["MaxProd"] >= 74.99,
            "Check outlet " + str(i),
        )
        r["gas" + str(i)] = a["CurrentProd"]
    return r


def collect(path, count):
    f.need(2 <= count <= 360, "Use 2 to 360 readings")
    with path.open("x") as stream:
        for i in range(count):
            if i:
                time.sleep(6)
            for retry in range(4):
                try:
                    row = sample()
                    break
                except OSError:
                    if retry == 3:
                        raise
                    time.sleep(0.5)
            print(json.dumps(row), file=stream, flush=True)


def check(rows, save):
    f.need(len(rows) >= 2, "Missing readings")
    gas = {g["node"]: g for g in save["gas"]}
    f.need(
        len(save["gas"]) == 2
        and set(gas) == {40, 42}
        and all(g["net"] is not None for g in gas.values())
        and gas[40]["net"] != gas[42]["net"],
        "Inspect nitrogen networks",
    )
    for node, site, potential in ((40, "N2", 0.52), (42, "N3", 0.5)):
        g = gas[node]
        f.need(
            g["site"] == site
            and abs(g["clock"] - potential) < 0.0001
            and g["connected"] > 1,
            "Check saved " + site,
        )
    start, end = rows[0], rows[-1]
    seconds = end["play"] - start["play"]
    f.need(
        seconds >= 240
        and 0 <= start["play"] - save["play"] <= 300
        and 0 <= start["at"] - save["at"] <= 360,
        "Need four minutes following a recent save",
    )
    for a, b in pairwise(rows):
        f.need(
            0 < b["play"] - a["play"] <= 18
            and 0 < b["at"] - a["at"] <= 22
            and a["epoch"] == b["epoch"],
            "Gap or reload",
        )
        f.need(
            a["N2"] <= b["N2"] and a["N3"] <= b["N3"],
            "Dispatch stock changed during test",
        )
    for row in rows:
        c = row["n2clock"]
        f.need(
            c["actor"] == n.N2
            and abs(c["pending"] - 0.52) < 0.0001
            and abs(c["clock"] - 0.52) < 0.0001
            and row["frames"] == 52
            and row["cooling"] == 50
            and row["n2active"]
            and row["n3active"],
            "Check blender duty",
        )
        f.need(
            not row["trip"]
            and not row["discharge"]
            and row["battery"] >= 99
            and row["spare"] >= 350,
            "Check grid",
        )
        f.need(
            row["gas"] >= 900
            and row["inlet"] >= 15
            and row["inputs"]["Nitrogen Gas"] >= 25
            and row["feed"] > 0
            and row["inputs"]["Heavy Modular Frame"] > 0,
            "Check blender feed",
        )
    figures = {
        "seconds": seconds,
        "samples": len(rows),
        "minimum_spare": min(x["spare"] for x in rows),
    }
    for site, design in (("N2", 0.78), ("N3", 3)):
        receipts = end[site] - start[site]
        f.need(
            abs(receipts - seconds * design / 60) <= 1.05,
            "Check " + site + " dock arrivals",
        )
        figures[site] = receipts
    return figures


def draw(rows, save, out):
    import ezdxf
    import matplotlib
    from ezdxf.enums import TextEntityAlignment as Align

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    result = check(rows, save)
    out.mkdir(parents=True, exist_ok=True)
    doc = ezdxf.new("R2010", setup=True)
    doc.units = 0
    m = doc.modelspace()
    ink, muted, green, blue = "#162f48", "#4e6273", "#007160", "#235ead"
    for layer, aci in (("NOTE", 7), ("N2", 3), ("N3", 5), ("MEASURED", 4)):
        doc.layers.add(layer, color=aci)
    fig = plt.figure(figsize=(16, 9), facecolor="#f7fafb")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set(xlim=(0, 160), ylim=(0, 90))
    ax.axis("off")

    def line(pts, layer="NOTE", color=muted, width=1.2):
        m.add_lwpolyline(pts, dxfattribs={"layer": layer})
        ax.plot(*zip(*pts), color=color, lw=width)

    def label(x, y, s, size=14, col=ink, layer="NOTE", bold=False):
        ax.text(
            x,
            y,
            s,
            va="center",
            color=col,
            fontsize=size,
            weight="bold" if bold else "normal",
        )
        m.add_text(s, height=size * 0.099, dxfattribs={"layer": layer}).set_placement(
            (x, y), align=Align.MIDDLE_LEFT
        )

    label(
        7,
        84,
        "HAMBURG     /     TIER 9     /     NITROGEN SERVICES",
        13,
        muted,
        bold=True,
    )
    label(131, 84, "PFD    05.01     /     A", 13, muted, bold=True)
    label(7, 77, "Separate feeds for frames and cooling", 26, bold=True)
    label(
        7,
        71,
        "Rates per factory minute at the saved settings. Each nitrogen outlet is rated for 75 m³/min.",
        14,
        muted,
    )
    for site, col, y, source, gas, unit, feeds, dock, output in (
        (
            "N2",
            green,
            59,
            "Outlet 40",
            "19.5 m³ nitrogen",
            "N2    /    Blender at 52%",
            "39 casings and 0.78 heavy frames",
            "Frame dispatch",
            "0.78 fused frames",
        ),
        (
            "N3",
            blue,
            41,
            "Outlet 42",
            "75 m³ nitrogen",
            "N3    /    Blender at 50%",
            "6 heat sinks, 6 rubber and 15 m³ water",
            "Cooling dispatch",
            "3 cooling systems",
        ),
    ):
        for x, w, head, body in [
            (7, 33, source, gas),
            (48, 62, unit, feeds),
            (118, 35, dock, output),
        ]:
            line(
                [(x, y - 6), (x + w, y - 6), (x + w, y + 6), (x, y + 6), (x, y - 6)],
                site,
                col,
                1.5,
            )
            label(x + 2, y + 2, head, 15, col, site, True)
            label(x + 2, y - 2.5, body, 13, ink, site)
        for x in [40, 110]:
            line(
                [
                    (x, y),
                    (x + 8, y),
                    (x + 6.5, y + 1.1),
                    (x + 8, y),
                    (x + 6.5, y - 1.1),
                ],
                site,
                col,
                2,
            )
    start, end = rows[0], rows[-1]
    seconds = result["seconds"]
    label(
        7,
        29,
        "DISPATCH RECEIPTS    /    " + str(seconds) + " GAME SECONDS",
        13,
        muted,
        bold=True,
    )
    for site, x, col in (("N2", 7, green), ("N3", 82, blue)):
        label(
            x,
            24,
            f"{site}     {start[site]} to {end[site]}     /     {result[site]} received",
            16,
            col,
            "MEASURED",
            True,
        )
        xs = [x + 70 * (row["play"] - start["play"]) / seconds for row in rows]
        ys = [11 + 9 * (row[site] - start[site]) / result[site] for row in rows]
        line([(x, 21), (x, 10), (x + 70, 10)])
        points = [(xs[0], ys[0])]
        for i in range(1, len(rows)):
            if ys[i] != ys[i - 1]:
                points.extend([(xs[i], ys[i - 1]), (xs[i], ys[i])])
        if points[-1][0] < xs[-1]:
            points.append((xs[-1], ys[-1]))
        line(points, "MEASURED", col, 2.3)
    label(
        7,
        5,
        f"{len(rows)} readings    /    Minimum main grid spare {result['minimum_spare']:,.0f} MW    /    No battery discharge    /    Saved world {save['hash'][:12]}    /    Schematic only",
        12,
        muted,
    )
    path = out / "Tier9-nitrogen.dxf"
    doc.saveas(path)
    f.need(not ezdxf.readfile(path).audit().has_errors, "DXF validation failed")
    fig.savefig(out / "Tier9-nitrogen.png", dpi=130)
    plt.close(fig)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "save_report",
        type=Path,
        help="Use a fresh .sav with --collect, otherwise the recorded handover JSON",
    )
    parser.add_argument("trace", type=Path)
    parser.add_argument("--collect", type=int)
    args = parser.parse_args()
    if args.collect is not None:
        import phase4_reconcile as reconcile

        report = reconcile.census(args.save_report, handover=True)
        reconcile.check_clear(report)
        with args.trace.with_suffix(".handover.json").open("x") as output:
            json.dump(report, output, indent=2)
        collect(args.trace, args.collect)
        raise SystemExit(0)
    print(
        draw(
            [json.loads(s) for s in args.trace.read_text().splitlines()],
            json.loads(args.save_report.read_text()),
            ROOT / "site-cad",
        )
    )
