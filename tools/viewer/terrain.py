"""Terrain for the 3D viewer: a height grid over the whole map plus a detailed patch over the base.
Usage: python3 -I terrain.py <outdir> [--grid 512] [--cell 4] [--heightmap <file.npy> --hm-bounds west,east,north,south]
Reads <outdir>/ground.json, world.json (map bounds) and the map textures (tiles.json, tex-world.jpg, tex-base.jpg; else
map.jpg). Writes <outdir>/terrain.json, terrain.bin (whole map) and terrain-base.bin (the base patch): float32 metres,
row-major from the north edge to the south edge, west to east.

Heights are APPROXIMATE unless --heightmap is given (no height data is published for the game):
- whole map: interpolated from ground samples in game data and the save (resource nodes, collectibles, loot, creature
  spawns, drop pods, plants). Samples that disagree with their neighbours (caves, ledges) are dropped.
- water: lakes, rivers and sea are found by colour in the map image and flattened to a level taken from their shore
  (or from your water extractors, which float on the water).
- base patch (--cell m, default 4): adds your buildings and rails as ground samples where they are near the natural
  ground and not standing on a foundation, then carves the ground down under every foundation and building, so the
  terrain never covers a floor. Floors on stilts or buried deep are left alone.
--heightmap: a real height grid (metres, row 0 = north) with its world bounds in metres, e.g. one taken from the installed
game; it replaces the interpolation (water, building samples and carving still apply).
- resource nodes always have ground under them: where the interpolated ground is lower than a node (spires, ledges and
  cliff tops the samples are too sparse to show), it is raised in a steep cone up to the node.
"""
import json, os, sys
import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.interpolate import RBFInterpolator, RegularGridInterpolator
from scipy.spatial import cKDTree

Image.MAX_IMAGE_PIXELS = 80_000_000


def opt(argv, k, d):
    return argv[argv.index(k) + 1] if k in argv else d


def interp(P, X, Y, smoothing):
    """Scattered (x, y, z) -> grid: local thin-plate spline (32 neighbours), clamped to the range of the nearest samples
    (+-15 m) so it cannot overshoot far from them."""
    q = np.stack([X.ravel(), Y.ravel()], 1)
    Z = RBFInterpolator(P[:, :2], P[:, 2], neighbors=32, kernel="thin_plate_spline", smoothing=smoothing)(q)
    _, idx = cKDTree(P[:, :2]).query(q, k=8)
    Z = np.clip(Z, P[idx, 2].min(1) - 15.0, P[idx, 2].max(1) + 15.0)
    return Z.reshape(X.shape)


def bilinear(Z, b, X, Y):
    """Sample grid Z (bounds b: west, east, north, south) at points X, Y."""
    f = RegularGridInterpolator((np.linspace(b[2], b[3], Z.shape[0]), np.linspace(b[0], b[1], Z.shape[1])), Z, bounds_error=False, fill_value=None)
    return f(np.stack([Y.ravel(), X.ravel()], 1)).reshape(np.shape(X))


def water_mask(img, ib, X, Y, px_m):
    """Water by colour (blue, saturated) in the map image (bounds ib) sampled at X, Y; the image is first reduced to ~px_m m/px."""
    w_m = ib[1] - ib[0]
    k = max(1, int(round(px_m / (w_m / img.size[0]))))
    im = img.resize((max(1, img.size[0] // k), max(1, img.size[1] // k)), Image.BOX) if k > 1 else img
    a = np.asarray(im.convert("RGB")).astype(np.float32) / 255
    r, g, bb = a[..., 0], a[..., 1], a[..., 2]
    mx, mn = a.max(-1), a.min(-1)
    m = (bb > r + 0.08) & (bb >= g - 0.02) & ((mx - mn) / (mx + 1e-6) > 0.25) & (mx > 0.15)
    m = ndimage.binary_closing(np.pad(ndimage.binary_opening(m), 3, mode="edge"), iterations=2)[3:-3, 3:-3]   # padded: the edges stay as they are
    j = np.clip(((X - ib[0]) / (ib[1] - ib[0]) * m.shape[1]).astype(int), 0, m.shape[1] - 1)
    i = np.clip(((Y - ib[2]) / (ib[3] - ib[2]) * m.shape[0]).astype(int), 0, m.shape[0] - 1)
    inside = (X >= ib[0]) & (X <= ib[1]) & (Y >= ib[2]) & (Y <= ib[3])
    return m[i, j] & inside


def flatten_water(Z, mask, X, Y, extractors, cell, sea=None):
    """Each connected water body becomes flat at its level: the median height of your water extractors in it, the sea level
    for water touching the grid edge (when given), else a low percentile of its shore. The shore is lifted to just above the
    level so no land sits under the water surface. Specks under 300 m2 are ignored (blue roofs, puddles)."""
    lab, n = ndimage.label(mask)
    if not n:
        return Z, []
    Z = Z.copy()
    ring_n = max(1, int(round(20 / cell)))
    ex = np.array(extractors, dtype=np.float64).reshape(-1, 3)
    levels = []
    objs = ndimage.find_objects(lab)
    for k, sl in enumerate(objs, start=1):
        pad = ring_n + 2
        s = (slice(max(0, sl[0].start - pad), sl[0].stop + pad), slice(max(0, sl[1].start - pad), sl[1].stop + pad))
        comp = lab[s] == k
        if comp.sum() * cell * cell < 300:
            continue
        edge = sl[0].start == 0 or sl[1].start == 0 or sl[0].stop == lab.shape[0] or sl[1].stop == lab.shape[1]
        ring = ndimage.binary_dilation(comp, iterations=ring_n) & ~mask[s]
        zr = Z[s][ring]
        level = float(np.percentile(zr, 15)) if zr.size else float(np.median(Z[s][comp]))
        src = "shore"
        if edge and sea is not None:
            level, src = sea, "sea"
        elif len(ex):
            xs, ys = X[s][comp], Y[s][comp]
            near = cKDTree(np.stack([xs, ys], 1)).query(ex[:, :2], distance_upper_bound=cell * 3)[0] < np.inf
            if near.any():
                level, src = float(np.median(ex[near, 2])) - 0.3, "extractors"
        sub = Z[s]
        sub[comp] = level - 0.6
        lift = ndimage.binary_dilation(comp, iterations=1) & ~comp
        sub[lift] = np.maximum(sub[lift], level + 0.2)
        Z[s] = sub
        if comp.sum() * cell * cell > 40000:
            levels.append({"cells": int(comp.sum()), "level": round(level, 1), "from": src})
    return Z, levels


def lift(Z, b, cell, pts, slope=3.0, rmax=160.0):
    """Ground at least up to each point (resource nodes sit on the ground): a steep cone (about 72 degrees, like the rock stacks) with a flat top
    of 4 m, or one cell, around each point that stands above the grid. Returns how many points were lifted more than 3 m."""
    W, N = b[0], b[2]
    ny, nx = Z.shape
    top, n = max(4.0, cell * 0.75), 0
    for x, y, z in pts:
        j, i = (x - W) / cell, (y - N) / cell
        if not (0 <= j <= nx - 1 and 0 <= i <= ny - 1):
            continue
        zt = z - 0.5
        if zt - Z[int(round(i)), int(round(j))] > 3.0:
            n += 1
        j0, j1 = max(0, int(np.floor(j - rmax / cell))), min(nx - 1, int(np.ceil(j + rmax / cell)))
        i0, i1 = max(0, int(np.floor(i - rmax / cell))), min(ny - 1, int(np.ceil(i + rmax / cell)))
        gx, gy = np.meshgrid(W + np.arange(j0, j1 + 1) * cell - x, N + np.arange(i0, i1 + 1) * cell - y)
        h = zt - np.maximum(0.0, np.hypot(gx, gy) - top) * slope
        sub = Z[i0:i1 + 1, j0:j1 + 1]
        np.maximum(sub, h, out=sub)
    return n


def carve(Z, b, cell, items, dz, margin=0.3):
    """Ground no higher than z + dz inside each rotated footprint [x, y, z, half w, half l, yaw]."""
    W, N = b[0], b[2]
    ny, nx = Z.shape
    for x, y, z, hw, hl, a in items:
        r = np.hypot(hw, hl) + margin
        j0, j1 = int(np.floor((x - r - W) / cell)), int(np.ceil((x + r - W) / cell))
        i0, i1 = int(np.floor((y - r - N) / cell)), int(np.ceil((y + r - N) / cell))
        j0, i0, j1, i1 = max(j0, 0), max(i0, 0), min(j1, nx - 1), min(i1, ny - 1)
        if j0 > j1 or i0 > i1:
            continue
        gx, gy = np.meshgrid(W + np.arange(j0, j1 + 1) * cell - x, N + np.arange(i0, i1 + 1) * cell - y)
        c, s = np.cos(a), np.sin(a)
        u, v = gx * c + gy * s, -gx * s + gy * c
        inside = (np.abs(u) <= hw + margin) & (np.abs(v) <= hl + margin)
        sub = Z[i0:i1 + 1, j0:j1 + 1]
        sub[inside] = np.minimum(sub[inside], z + dz)


def main(argv):
    out = argv[1]
    n = int(opt(argv, "--grid", "512"))
    cell = float(opt(argv, "--cell", "4"))
    mp = json.load(open(os.path.join(out, "world.json")))["map"]
    gj = json.load(open(os.path.join(out, "ground.json")))
    tiles = json.load(open(os.path.join(out, "tiles.json"))) if os.path.exists(os.path.join(out, "tiles.json")) else {}
    W, E, N, S = mp["west"], mp["east"], mp["north"], mp["south"]
    wb = (W, E, N, S)
    nx, ny = n, max(2, int(round(n * (S - N) / (E - W))))
    X, Y = np.meshgrid(np.linspace(W, E, nx), np.linspace(N, S, ny))
    cellW = (E - W) / (nx - 1)

    hm = opt(argv, "--heightmap", None)
    P = np.array(gj["points"], dtype=np.float64).reshape(-1, 3)
    P = P[(P[:, 0] > W) & (P[:, 0] < E) & (P[:, 1] > N) & (P[:, 1] < S)]
    _, idx = cKDTree(P[:, :2]).query(P[:, :2], k=12)
    P = P[np.abs(P[:, 2] - np.median(P[idx, 2], axis=1)) < 20.0]       # caves and ledges disagree with their neighbours
    if hm:
        Z0 = np.load(hm).astype(np.float64)
        hb = tuple(float(v) for v in opt(argv, "--hm-bounds", "").split(","))
        natural = lambda XX, YY: bilinear(Z0, hb, XX, YY)
        Zw = natural(X, Y)
        source = f"heightmap {os.path.basename(hm)} ({Z0.shape[1]} x {Z0.shape[0]})"
    else:
        Zw = interp(P, X, Y, 300.0)
        d = cKDTree(P[:, :2]).query(np.stack([X.ravel(), Y.ravel()], 1))[0].reshape(X.shape)
        sea = float(np.percentile(P[:, 2], 1)) - 25.0
        wgt = np.clip((d - 250.0) / 400.0, 0, 1)                         # open sea, map edge: down to below the lowest shore
        Zw = Zw * (1 - wgt) + sea * wgt
        natural = None
        source = f"approximate: interpolated from {len(P)} ground samples (resource nodes, collectibles, loot, creature spawns, drop pods, plants)"

    def image(key, fallback):
        t = tiles.get(key)
        if t and os.path.exists(os.path.join(out, t["image"])):
            return Image.open(os.path.join(out, t["image"])), (t["west"], t["east"], t["north"], t["south"])
        if fallback and os.path.exists(os.path.join(out, mp["image"])):
            return Image.open(os.path.join(out, mp["image"])), wb
        return None, None

    ext = gj.get("waterLevels") or []
    img, ib = image("world", True)
    lakes, sea = [], None
    if img is not None:
        wm = water_mask(img, ib, X, Y, cellW / 2)
        lab, _ = ndimage.label(wm)
        edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
        ocean = np.isin(lab, edge[edge > 0])
        coast = ndimage.binary_dilation(ocean, iterations=3) & ~ocean
        cz = bilinear(np.where(coast, 1.0, 0.0), wb, P[:, 0], P[:, 1]) > 0.5      # samples on the coast
        if cz.sum() > 20:
            sea = float(np.percentile(P[cz, 2], 10)) - 1.0
        Zw, lakes = flatten_water(Zw, wm, X, Y, ext, cellW, sea)
        source += "; water flattened from the map image" + (f" (sea level {sea:.0f} m from {int(cz.sum())} coast samples)" if sea is not None else "")
    NODES = np.array(gj.get("nodes") or [], dtype=np.float64).reshape(-1, 3)
    lifted = lift(Zw, wb, cellW, NODES) if len(NODES) else 0
    if lifted:
        source += f"; raised under {lifted} resource nodes on spires and ledges"

    meta = {"nx": nx, "ny": ny, "west": W, "east": E, "north": N, "south": S, "cellM": round(cellW, 1), "source": source,
            "file": "terrain.bin", "dtype": "float32", "order": "row-major, north to south, west to east", "water": lakes[:40]}

    base = gj.get("base")
    if base:
        x0, y0, x1, y1 = (float(v) for v in base)
        bnx, bny = int(round((x1 - x0) / cell)) + 1, int(round((y1 - y0) / cell)) + 1
        x1, y1 = x0 + (bnx - 1) * cell, y0 + (bny - 1) * cell
        bb = (x0, x1, y0, y1)
        BX, BY = np.meshgrid(np.linspace(x0, x1, bnx), np.linspace(y0, y1, bny))
        floors = np.array(gj.get("floors") or [], dtype=np.float64).reshape(-1, 6)
        feet = np.array(gj.get("feet") or [], dtype=np.float64).reshape(-1, 6)
        Pin = P[(P[:, 0] > x0 - 800) & (P[:, 0] < x1 + 800) & (P[:, 1] > y0 - 800) & (P[:, 1] < y1 + 800)]
        nat = lambda pts: (natural or (lambda xx, yy: bilinear(Zw, wb, xx, yy)))(pts[:, 0], pts[:, 1])
        extra = []
        if len(floors):
            zt = nat(floors)
            ok = np.abs(floors[:, 2] - zt) < 12.0                          # near the ground: not on stilts, not buried
            extra.append(np.stack([floors[ok, 0], floors[ok, 1], floors[ok, 2] - 0.3], 1))
        if len(feet):
            on_floor = np.zeros(len(feet), bool)
            if len(floors):
                tr = cKDTree(floors[:, :2])
                for k, nb in enumerate(tr.query_ball_point(feet[:, :2], r=6.0)):
                    on_floor[k] = any(abs(feet[k, 2] - floors[j, 2]) < 0.6 for j in nb)
            zt = nat(feet)
            ok = ~on_floor & (np.abs(feet[:, 2] - zt) < 15.0)
            extra.append(feet[ok, :3])
        used = sum(len(e) for e in extra)
        Q = np.concatenate([Pin] + extra) if extra else Pin
        if natural:
            Zb = natural(BX, BY)
            if used:   # nudge the real heightmap towards the buildings' ground only where they are
                Zs = interp(Q, BX, BY, 300.0)
                dd = cKDTree(np.concatenate(extra)[:, :2]).query(np.stack([BX.ravel(), BY.ravel()], 1))[0].reshape(BX.shape)
                w = np.clip(1 - dd / 30.0, 0, 1)
                Zb = Zb * (1 - w) + Zs * w
        else:
            Zb = interp(Q, BX, BY, 300.0)
        bimg, bib = image("base", False)
        if bimg is None:
            bimg, bib = img, ib
        if bimg is not None:
            Zb, _ = flatten_water(Zb, water_mask(bimg, bib, BX, BY, cell / 2), BX, BY, ext, cell, None)
            # water the whole-map grid called sea stays at sea level in the patch too
            seaw = bilinear(np.where(np.abs(Zw - ((sea or 0) - 0.6)) < 0.01, 1.0, 0.0), wb, BX, BY) > 0.5 if sea is not None else None
            if seaw is not None:
                Zb[seaw] = sea - 0.6
        if len(NODES):
            lift(Zb, bb, cell, NODES)
        if len(floors):
            carve(Zb, bb, cell, floors, -0.15)
        if len(feet):
            carve(Zb, bb, cell, feet, -0.1)
        # seam: the patch's outer 100 m blends into the whole-map grid so the two meshes meet
        de = np.minimum.reduce([BX - x0, x1 - BX, BY - y0, y1 - BY])
        w = np.clip(de / 100.0, 0, 1)
        Zb = Zb * w + bilinear(Zw, wb, BX, BY) * (1 - w)
        # and the whole-map grid takes the patch inside it (hidden behind the patch, but used for picking and far views)
        inside = (X > x0) & (X < x1) & (Y > y0) & (Y < y1)
        Zw[inside] = bilinear(Zb, bb, X[inside], Y[inside])
        Zb.astype(np.float32).tofile(os.path.join(out, "terrain-base.bin"))
        meta["base"] = {"nx": bnx, "ny": bny, "west": x0, "east": x1, "north": y0, "south": y1, "cellM": cell, "file": "terrain-base.bin",
                        "buildingSamples": int(used), "carved": {"floors": int(len(floors)), "feet": int(len(feet))}}
        meta["source"] += f"; base patch {cell:g} m with {used} building and rail ground samples, carved under foundations and buildings"

    Zw = Zw.astype(np.float32)
    Zw.tofile(os.path.join(out, "terrain.bin"))
    meta["minZ"], meta["maxZ"] = float(Zw.min()), float(Zw.max())
    json.dump(meta, open(os.path.join(out, "terrain.json"), "w"), indent=1)
    print(json.dumps({"terrain": f"{nx} x {ny}", "cellM": meta["cellM"], "base": meta.get("base", {}).get("nx") and f"{meta['base']['nx']} x {meta['base']['ny']}",
                      "z": [round(meta["minZ"]), round(meta["maxZ"])], "waterBodies": len(lakes), "source": source}))


if __name__ == "__main__":
    main(sys.argv)
