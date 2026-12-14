"""Find flat, free plots for a site of a given size near a point, on the save's (approximate) terrain.

A plot is free when no building, belt, pipe, rail or hypertube of the save is under it, no resource node is within 10 m
of it (unless --allow-nodes), no lake the save draws water from is within 60 m, and no part of it is on the sea (unless
--allow-water). Among the free plots it ranks the flattest (ground range p5..p95 under the slab), then the nearest
(--dist-weight: how many metres of ground range a metre of distance is worth). The floor z is the ground's 95th
percentile, rounded up, so at most 5 % of the slab touches the ground above the floor; the rest stands on fill or
foundations.
Approximate: the terrain is interpolated (docs: tools/viewer/terrain.py); check the plot in the game before building.

Usage: python3 -I studies/find-site.py <sf-game-data.json> <viewer-run> --near x,y --size L,W [--radius 600] [--step 16]
           [--rotate] [--max-range 12] [--top 6] [--allow-nodes] [--allow-water] [--dist-weight 0.01] [--keep-out x0,x1,y0,y1 ...] [--json]
"""
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import ground as GR  # noqa: E402


def opt(k, d=None):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d


def main():
    gd_all = json.load(open(sys.argv[1]))
    G = GR.Ground(sys.argv[2])
    nx, ny = (float(v) for v in opt("--near").split(","))
    L, W = (float(v) for v in opt("--size").split(","))
    radius, step = float(opt("--radius", "600")), float(opt("--step", "16"))
    max_range, top = float(opt("--max-range", "12")), int(opt("--top", "6"))
    dist_w = float(opt("--dist-weight", "0.01"))   # score = ground range (m) + dist_w x distance from --near (m)
    keep = [tuple(float(v) for v in sys.argv[i + 1].split(",")) for i, a in enumerate(sys.argv) if a == "--keep-out"]
    nodes = [(n["x"] / 100, n["y"] / 100) for n in gd_all["resourceNodes"]
             if abs(n["x"] / 100 - nx) < radius + L and abs(n["y"] / 100 - ny) < radius + L]
    B = np.array([(b[0], b[1]) for b in G.buildings if abs(b[0] - nx) < radius + L and abs(b[1] - ny) < radius + L]) if G.buildings else np.zeros((0, 2))
    sea = max(set(G.water), key=list(G.water).count) if G.water else -1e9
    shapes = [(L, W)] + ([(W, L)] if "--rotate" in sys.argv else [])
    out = []
    for cx in np.arange(nx - radius, nx + radius + 1, step):
        for cy in np.arange(ny - radius, ny + radius + 1, step):
            d = math.hypot(cx - nx, cy - ny)
            if d > radius:
                continue
            for (a, b) in shapes:
                x0, x1, y0, y1 = cx - a / 2, cx + a / 2, cy - b / 2, cy + b / 2
                if any(not (x1 < k[0] or x0 > k[1] or y1 < k[2] or y0 > k[3]) for k in keep):
                    continue
                if len(B) and np.any((B[:, 0] > x0 - 2) & (B[:, 0] < x1 + 2) & (B[:, 1] > y0 - 2) & (B[:, 1] < y1 + 2)):
                    continue
                if "--allow-nodes" not in sys.argv and any(x0 - 10 < px < x1 + 10 and y0 - 10 < py < y1 + 10 for px, py in nodes):
                    continue
                if any(x0 - 60 < lx < x1 + 60 and y0 - 60 < ly < y1 + 60 for lx, ly, _ in G.lakes):
                    continue
                s = G.box(x0, x1, y0, y1, step=8.0)
                if s["min"] < sea + 1.0 and "--allow-water" not in sys.argv:   # not on the sea (or a shore cell of it)
                    continue
                rng = s["p95"] - s["p5"]
                if rng > max_range:
                    continue
                z = math.ceil(s["p95"])
                out.append({"center": [round(float(cx), 1), round(float(cy), 1), z], "size": [a, b], "rangeM": round(float(rng), 1),
                            "groundMin": round(s["min"], 1), "groundMax": round(s["max"], 1), "fillAvgM": round(float(np.mean(z - s["z"])), 1),
                            "distM": round(d, 1), "score": round(float(rng) + dist_w * d, 2)})
    out.sort(key=lambda r: r["score"])
    # keep distinct plots (no two within half a site of each other)
    best = []
    for r in out:
        if all(math.hypot(r["center"][0] - q["center"][0], r["center"][1] - q["center"][1]) > max(L, W) / 2 for q in best):
            best.append(r)
        if len(best) >= top:
            break
    if "--json" in sys.argv:
        print(json.dumps(best, indent=1))
        return
    print(f"# Plots {L:g} x {W:g} m within {radius:g} m of {nx:g}, {ny:g} (ground range <= {max_range:g} m; approximate terrain)\n")
    print("| # | Centre x, y, floor z | Size | Ground range | Ground min..max | Avg fill | Distance |")
    print("|---|---|---|---|---|---|---|")
    for k, r in enumerate(best):
        c = r["center"]
        print(f"| {k + 1} | {c[0]:g}, {c[1]:g}, {c[2]} | {r['size'][0]:g} x {r['size'][1]:g} | {r['rangeM']} m | {r['groundMin']}..{r['groundMax']} | {r['fillAvgM']} m | {r['distM']} m |")
    if not best:
        print("no free plot that flat: raise --max-range, widen --radius or make the site smaller")


if __name__ == "__main__":
    main()
