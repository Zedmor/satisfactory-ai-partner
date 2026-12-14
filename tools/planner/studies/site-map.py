"""Map of a hub module's site and its connections on the save's terrain (docs/22): the picture a design agent looks at.

Usage: .venv/bin/python -I studies/site-map.py <base-run> <viewer-run> <out.png> [--site HUB] [--box x0,x1,y0,y1]
Draws the approximate ground (colour and 5 m contours), the save's buildings (rail red, belts orange, pipes blue,
hypertubes purple, pipes light blue), the module's pad, building, site works, docks and ports as built (with its yaw), the routed links
(rail red, belts magenta, roads navy) with their crossings, collector lines inside the source plants (dashed, a diamond per dock), straight estimates dashed. North is up.
"""
import json
import os
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import ground as GR  # noqa: E402
import hub as HB  # noqa: E402


def opt(k, d=None):
    return sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d


def main():
    run, vrun, out = sys.argv[1], sys.argv[2], sys.argv[3]
    sid = opt("--site", "HUB")
    m = json.load(open(os.path.join(run, "masterplan.json")))
    site = next(s for s in m["sites"] if s["id"] == sid)
    lay_p = os.path.join(run, "facilities", sid, "layout.json")
    fac = json.load(open(lay_p))["facility"] if os.path.exists(lay_p) else None
    L = fac["module"]["lengthM"] if fac and fac.get("module") else HB.geometry(site)["lengthM"]
    links = [l for l in m["links"] if sid in (l.get("from"), l.get("to")) or (l["mode"] == "rail" and l.get("forced"))]
    if opt("--box"):
        x0, x1, y0, y1 = [float(v) for v in opt("--box").split(",")]
    else:
        pts = [[site["x"], site["y"]]] + [p[:2] for l in links for p in (l.get("points") or []) + ((l.get("collector") or {}).get("points") or [])]
        a = np.array(pts)
        x0, y0 = a.min(axis=0) - 60.0
        x1, y1 = a.max(axis=0) + 60.0
        cx, cy, half = (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, y1 - y0, 400.0) / 2
        x0, x1, y0, y1 = cx - half, cx + half, cy - half, cy + half
    G = GR.Ground(vrun)
    step = max(2.0, (x1 - x0) / 300.0)
    X, Y = np.meshgrid(np.arange(x0, x1, step), np.arange(y0, y1, step))
    Z = G.z(X.ravel(), Y.ravel()).reshape(X.shape)
    fig, ax = plt.subplots(figsize=(12, 12))
    cs = ax.contourf(X, Y, Z, levels=30, cmap="terrain", alpha=0.65)
    fig.colorbar(cs, ax=ax, shrink=0.6, label="ground z (m, approximate)")
    zl = np.nanmin(Z) // 5 * 5
    ax.contour(X, Y, Z, levels=np.arange(zl, np.nanmax(Z) + 5, 5), colors="k", linewidths=0.25)
    col = {"Railway": "red", "Conveyor Belt": "orange", "Pipeline": "deepskyblue", "Hypertube": "purple"}
    for bx, by, bz, label, r in G.buildings:
        if x0 <= bx <= x1 and y0 <= by <= y1:
            ax.plot(bx, by, ".", ms=1.5, color=col.get(label, "black"))
    W_ = lambda x, y: HB.to_world(site, L, x, y)   # drawn local -> world, as built, with the module's yaw

    def rect(x0_, x1_, y0_, y1_, **kw):
        c = [W_(x0_, y0_), W_(x1_, y0_), W_(x1_, y1_), W_(x0_, y1_)]
        ax.add_patch(plt.Polygon([p[:2] for p in c], closed=True, **kw))
    if fac and fac.get("site"):
        pad = fac.get("worldPad")
        if pad:
            ax.add_patch(plt.Rectangle((pad["x0"], pad["y0"]), pad["x1"] - pad["x0"], pad["y1"] - pad["y0"], fill=False, ec="k", ls=":", lw=1))
        for a in fac["site"]["areas"]:
            rect(a["x0"], a["x1"], a["y0"], a["y1"], fill=False, ec="green", lw=1)
            p = W_((a["x0"] + a["x1"]) / 2, (a["y0"] + a["y1"]) / 2)
            ax.text(p[0], p[1], a["label"][:24], fontsize=6, color="darkgreen", ha="center")
        for r in fac["site"].get("reserved", []):
            rect(r["x0"], r["x1"], r["y0"], r["y1"], fill=False, ec="grey", ls="--", lw=0.8)
        rect(0, L, 0, HB.W, fill=True, fc="#5558", ec="k")
        p = W_(L / 2, HB.W / 2)
        ax.text(p[0], p[1], f"{sid} (yaw {HB.yaw_of(site)})", fontsize=8, color="white", ha="center", va="center")
        for mm in fac["site"]["machines"]:
            p = W_(mm["x"], mm["y"])
            ax.plot(p[0], p[1], "s", color="k", ms=4)
            ax.text(p[0] + 3, p[1] - 3, mm["tag"], fontsize=6)
        for r in fac["site"].get("rails", []):
            q = np.array([W_(pt[0], pt[1]) for pt in r["points"]])
            ax.plot(q[:, 0], q[:, 1], "-", color="darkred", lw=2)
        for pt in fac.get("ports", []):
            p = W_(pt["x"], pt["y"])
            ax.plot(p[0], p[1], "^", color="m", ms=5)
            ax.text(p[0] + 2, p[1] + 5, pt["id"], fontsize=5, color="m")
    S = {s["id"]: s for s in m["sites"]}
    lc = {"rail": "red", "belt": "magenta", "truck": "navy", "pipe": "cyan", "power": "gold"}
    for l in links:
        c = lc.get(l["mode"], "black")
        if l.get("points"):
            q = np.array([p[:2] for p in l["points"]])
            ax.plot(q[:, 0], q[:, 1], "-", lw=2, color=c)
            ax.text(*q[len(q) // 2], l["id"], fontsize=8, color=c, clip_on=True, fontweight="bold")
        elif l.get("from") in S and l.get("to") in S and l["mode"] != "train":
            a, b = S[l["from"]], S[l["to"]]
            ax.plot([a["x"], b["x"]], [a["y"], b["y"]], "--", color=c, lw=1.2)
            ax.text((a["x"] + b["x"]) / 2, (a["y"] + b["y"]) / 2, l["id"] + " (straight)", fontsize=7, color=c, clip_on=True)
        cc = l.get("collector")
        if cc and cc.get("points"):   # the collector line inside the source plant, past its docks (a merger at each)
            q = np.array([p[:2] for p in cc["points"]])
            ax.plot(q[:, 0], q[:, 1], "--", lw=1.6, color=c)
            for k, d in enumerate(cc["docks"]):
                ax.plot(d["at"][0], d["at"][1], "D", color=c, ms=5, mec="k", mew=0.5)
                ax.text(d["at"][0] + 4, d["at"][1] - 4, f"{k + 1} {'/'.join(d['items'])[:22]}", fontsize=5.5, color="k")
        for cr in l.get("crossings", []):
            ax.plot(cr["at"][0], cr["at"][1], "x", color="red", ms=9, mew=2)
    for s in m["sites"]:
        if x0 <= s["x"] <= x1 and y0 <= s["y"] <= y1 and s["id"] != sid:
            ax.plot(s["x"], s["y"], "o", color="k", ms=4)
            ax.text(s["x"] + 4, s["y"] + 4, s["id"], fontsize=7, clip_on=True)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y1, y0)   # game y runs south: north up
    ax.set_aspect("equal")
    ax.grid(lw=0.2)
    ax.set_xlabel("x (m, east)")
    ax.set_ylabel("y (m, south)")
    ax.set_title(f"{sid}: site and connections (north up; red x = crossing)")
    fig.savefig(out, dpi=100, bbox_inches="tight")
    print(json.dumps({"map": out, "box": [round(v) for v in (x0, x1, y0, y1)]}))


if __name__ == "__main__":
    main()
