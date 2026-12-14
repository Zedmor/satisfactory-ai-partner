"""Ground and existing buildings under a site, from a viewer run (tools/viewer/extract.mjs + terrain.py).

The terrain is approximate (interpolated from ground samples; a 4 m patch around the base from building and rail
samples), so every check built on it says so. Used by siteplan.py (G0: a site must not be buried, nor cover the save's
buildings) and by studies/find-site.py (flat, free plots).
"""
import json
import os

import numpy as np


class Ground:
    def __init__(self, vdir):
        t = json.load(open(os.path.join(vdir, "terrain.json")))
        self.t = t
        self.h = np.fromfile(os.path.join(vdir, t.get("file", "terrain.bin")), dtype=np.float32).reshape(t["ny"], t["nx"])
        self.base = None
        b = t.get("base")
        if b and os.path.exists(os.path.join(vdir, b.get("file", "terrain-base.bin"))):
            self.base = (b, np.fromfile(os.path.join(vdir, b["file"]), dtype=np.float32).reshape(b["ny"], b["nx"]))
        self.water = [w["level"] for w in t.get("water", [])]
        self.buildings = []
        self.lakes = []
        wf = os.path.join(vdir, "world.json")
        if os.path.exists(wf):
            w = json.load(open(wf))
            for g in w.get("groups", []):
                if g.get("cat") in ("resource",):
                    continue
                inst, size = g.get("inst") or [], g.get("size") or [4, 4, 4]
                for k in range(0, len(inst), 7):
                    self.buildings.append((inst[k], inst[k + 1], inst[k + 2], g.get("label") or g["key"], max(size[0], size[1]) / 2.0))
            # belts, pipes, rails and hypertubes of the save are obstacles too (power lines can be re-strung): segment
            # ends and midpoints, (x1, y1, z1, x2, y2, z2) per segment
            for kind, label in (("belts", "Conveyor Belt"), ("pipes", "Pipeline"), ("rails", "Railway"), ("hyper", "Hypertube")):
                a = (w.get("lines") or {}).get(kind) or []
                for k in range(0, len(a) - 5, 6):
                    x1, y1, z1, x2, y2, z2 = a[k:k + 6]
                    for t in (0.0, 0.5, 1.0):
                        self.buildings.append((x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, z1 + (z2 - z1) * t, label, 1.0))
            self.lakes = [tuple(v) for v in w.get("waterLevels", [])]   # (x, y, level) of the lakes the save draws water from

    @staticmethod
    def _bilinear(h, west, north, cell, x, y):
        fx = (np.asarray(x) - west) / cell
        fy = (np.asarray(y) - north) / cell   # rows run north to south (world y grows south)
        ny, nx = h.shape
        fx = np.clip(fx, 0, nx - 1.001); fy = np.clip(fy, 0, ny - 1.001)
        j, i = np.floor(fx).astype(int), np.floor(fy).astype(int)
        dx, dy = fx - j, fy - i
        return (h[i, j] * (1 - dx) * (1 - dy) + h[i, j + 1] * dx * (1 - dy) + h[i + 1, j] * (1 - dx) * dy + h[i + 1, j + 1] * dx * dy)

    def z(self, x, y):
        """Ground height (m) at world points x, y (arrays): the 4 m base patch where it covers them, else the coarse grid."""
        x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
        t = self.t
        cell = (t["east"] - t["west"]) / (t["nx"] - 1)
        out = self._bilinear(self.h, t["west"], t["north"], cell, x, y)
        if self.base:
            b, hb = self.base
            inside = (x >= b["west"]) & (x <= b["east"]) & (y >= b["north"]) & (y <= b["south"])
            if np.any(inside):
                out = np.where(inside, self._bilinear(hb, b["west"], b["north"], b["cellM"], x, y), out)
        return out

    def box(self, x0, x1, y0, y1, step=4.0):
        """Ground under a world box (x0..x1, y0..y1): min, p5, median, p95, max and the samples."""
        xs = np.arange(x0 + step / 2, x1, step); ys = np.arange(y0 + step / 2, y1, step)
        X, Y = np.meshgrid(xs, ys)
        Z = self.z(X.ravel(), Y.ravel())
        p = np.percentile(Z, [0, 5, 50, 95, 100])
        return {"min": float(p[0]), "p5": float(p[1]), "median": float(p[2]), "p95": float(p[3]), "max": float(p[4]), "z": Z}

    def covered(self, x0, x1, y0, y1, margin=2.0):
        """Existing buildings (the save's) whose centre lies inside the box (shrunk by margin)."""
        return [b for b in self.buildings if x0 + margin < b[0] < x1 - margin and y0 + margin < b[1] < y1 - margin]


def site_checks(G, f, buried_m=2.0, buried_share=0.05, high_m=20.0):
    """G0 checks of one footprint (world box, floor z): buried, very high, over water, on existing buildings."""
    fails, warns = [], []
    s = G.box(f["x0"], f["x1"], f["y0"], f["y1"])
    z = float(f["z"])
    above = s["z"] - z
    share = float(np.mean(above > buried_m))
    if share > buried_share and s["max"] - z > 4.0:
        fails.append(f"site {f['id']} is buried: the ground rises up to {s['max'] - z:.0f} m above its floor (z {z:.0f}) under "
                     f"{share:.0%} of it (ground {s['min']:.0f}..{s['max']:.0f} m; approximate terrain)")
    elif z - s["p5"] > high_m:
        warns.append(f"site {f['id']} stands up to {z - s['min']:.0f} m above the ground (ground {s['min']:.0f}..{s['max']:.0f} m, "
                     f"floor z {z:.0f}): tall supports or fill (approximate terrain)")
    if s["max"] - s["min"] > 24.0:
        warns.append(f"site {f['id']}: the ground under it varies {s['max'] - s['min']:.0f} m (approximate terrain): check the plot in the game")
    hit = G.covered(f["x0"], f["x1"], f["y0"], f["y1"])
    if hit:
        names = sorted({b[3] for b in hit})
        fails.append(f"site {f['id']} covers {len(hit)} existing building(s) of the save: {', '.join(names[:4])}{' …' if len(names) > 4 else ''}")
    return fails, warns, {"groundMin": round(s["min"], 1), "groundMedian": round(s["median"], 1), "groundMax": round(s["max"], 1),
                          "buriedShare": round(share, 3), "existingCovered": len(hit)}
