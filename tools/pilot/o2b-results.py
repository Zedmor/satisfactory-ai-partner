"""Render the commissioning interval. Treat FRM rates and dock receipts separately."""
import argparse
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "planner/runs/o2b/commission"


def window(rows):
    data = []
    for row in reversed(rows):
        if "shipped" not in row:
            break
        if data:
            newer = data[-1]
            if (not 0 < newer["play"] - row["play"] <= 20 or
                not 0 < newer["at"] - row["at"] <= 25 or
                newer.get("epoch") != row.get("epoch") or
                ("eastPickup" in newer) != ("eastPickup" in row) or
                any(newer.get(k,0) < row.get(k,0) for k in ("shipped", "computers", "eastPickup", "westPickup"))):
                break
        data.append(row)
    if not data or data[0]["play"] - data[-1]["play"] < 60:
        raise ValueError("Need a continuous minute of readings")
    return data[::-1]


def arrivals(first, last):
    sent = last["shipped"] - first["shipped"]
    collected = last["eastPickup"] - first["eastPickup"]
    produced = sent + collected + last["east"] - first["east"]
    if min(sent, collected, produced) < 0:
        raise ValueError("Check east dock freight receipts")
    return sent, collected, produced


def qualify(samples):
    data = window(samples)
    first, last = data[0], data[-1]
    if not first.get("epoch") or last["play"] - first["play"] < 600:
        raise ValueError("Collect ten continuous game minutes")
    if not all(
        r["central"] == [9600, 9600] and r["east"] >= 8000
        and len(r["generated"]) == 2 and min(r["generated"]) >= 166.6
        and len(r["running"]) == 5 and all(r["running"])
        and r["plastic"] >= 79.99 and r["fuel"] >= 26.66
        and r["battery"] >= 99 and r["reserve"] >= 350
        for r in data
    ):
        raise ValueError("Check east production, full bays and main grid")
    _, collected, received = arrivals(first, last)
    if collected < 200 or received <= 0:
        raise ValueError("Missing east dock receipts or Hamburg pickup")


def render(samples):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    data = window(samples)
    first, last = data[0], data[-1]
    t = [r["play"]-first["play"] for r in data]
    sent, collected, produced = arrivals(first, last)
    rate = 60*produced/t[-1]
    computers = last["computers"] - first["computers"]
    result = {"end": last["at"], "seconds": t[-1], "dockRate": rate, "produced": produced,
                  "shipped": sent, "collected": collected, "shippedTotal": last["shipped"], "computers": computers,
                  "minSpare": min(r["reserve"] for r in data), "last": last}
    ink, grey, aqua, amber, blue = "#f0f7fb", "#acc1d1", "#60ebcb", "#ffd074", "#6fc8ff"
    fig = plt.figure(figsize=(16, 10), facecolor="#0d1d2b")

    def text(x,y,s,c=ink,n=14):
        fig.text(x,y,s,color=c,fontsize=n,weight="bold" if c != grey else "normal")

    text(.052,.925,"O2B   /   East polymer works",ink,26)
    text(.66,.932,"DUTY     /     FIELD CHECK",amber)
    text(.052,.857,f"{sent:,} to R3   /   {collected:,} to Hamburg",aqua,19)
    text(.52,.857,f"{sum(min(r['generated'])>166 for r in data)}/{len(data)} readings at full generation",blue,19)
    full = all(r.get("central") == [9600, 9600] for r in data)
    detail = ("Both Hamburg plastic bays stayed full at 9,600 each." if full
              else "The two Hamburg plastic bays had space during this interval.")
    text(.052,.807,detail + " Each pickup counts once, at the east dock.",grey,13)
    panels=[
        ("EAST DOCK    /    PLASTIC", [r['east'] for r in data],aqua, None),
        ("PLASTIC WAITING AT REFINERIES", [sum(r['outlets']) for r in data], blue,None),
        ("EAST GENERATORS    /    MW", [sum(r['generated']) for r in data],amber,333.33),
        ("RESIDUAL FUEL    /    m³ PER MIN", [r['fuel'] for r in data],blue,26.67),
    ]
    for i,(title,y,c,goal) in enumerate(panels):
        x0=.068+.475*(i%2)
        y0=.535-.278*(i//2)
        ax=fig.add_axes([x0,y0,.39,.175],facecolor="#142e41")
        ax.plot(t,y,lw=2.2,color=c)
        if goal is not None:
            ax.axhline(goal,ls="--",color=grey,alpha=.8)
        if i in (0,3):
            margin=max(1,(max(y)-min(y))*.2)
            ax.set_ylim(min(y)-margin,max(max(y),goal or 0)+margin)
        else:
            ax.set_ylim(0,max(max(y),goal or 1)*1.14)
        ax.tick_params(colors=grey,labelsize=10)
        ax.set_xlim(0,t[-1])
        ax.grid(alpha=.14)
        text(x0,y0+.2,title,c,12)
    text(.052,.178,f"Dock arrivals    {produced} in {t[-1]} s    /    {rate:.1f} per min including backlog    •    Process    {last['plastic']:.1f} per min",ink,17)
    text(.052,.121,f"Arrivals = stock change plus {sent+collected} shipped across both routes. Minimum sampled grid reserve was {result['minSpare']:.0f} MW.",grey,13)
    text(.052,.068,"Time in game seconds. Dashed lines show design targets. The fuel trend uses the game’s productivity readings.",grey,12)
    fig.savefig(root/"O2B-operating.png",dpi=135)
    (root/"east-operating.json").write_text(json.dumps(result,indent=2)+"\n")
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--qualify", action="store_true")
    samples = [json.loads(s) for s in (root/"trunk-duty.jsonl").read_text().splitlines()]
    if parser.parse_args().qualify:
        qualify(samples)
    render(samples)
