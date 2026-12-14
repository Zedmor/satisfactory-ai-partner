"""Map imagery for the 3D viewer: the "terrain" tiles of satisfactoryinteractivemap.com (a top-down render of the world).
Usage: python3 -I fetch_tiles.py <outdir> [--zoom 4] [--patch x0,y0,x1,y1] [--patch-zoom 5] [--cache <dir>] [--offline]
  --patch   world metres (x east, y south) of the area to texture in more detail (the base); snapped out to whole tiles
Downloads each tile once into the cache (default <repo>/downloads/map-tiles/terrain/<z>/<y>/<x>.webp, gitignored), one
request at a time and 0.2 s apart, then assembles <outdir>/tex-world.jpg (+ tex-base.jpg) and <outdir>/tiles.json (bounds).
The tiles are game-derived imagery (content (c) Coffee Stain Studios): personal use only, never commit or share them.
World square (the site's tile grid): x -324698.83 .. 425301.17 cm, y -375000 .. 375000 cm; a tile at zoom z is 750000/2^z cm.
"""
import json, math, os, sys, time, urllib.error, urllib.request
import numpy as np
from PIL import Image
from scipy import ndimage

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../.."))
URL = "https://satisfactoryinteractivemap.com/tiles/terrain/{z}/{y}/{x}.webp"
MIN_X, MIN_Y, SIZE = -324698.832031, -375000.0, 750000.0   # cm
UA = "sf-viewer/0.1 (personal use; tiles cached locally)"
SEA = (15, 49, 74)   # the open sea colour of the tiles


def opt(argv, k, d):
    for i, a in enumerate(argv):
        if a == k and i + 1 < len(argv):
            return argv[i + 1]
        if a.startswith(k + "="):
            return a[len(k) + 1:]
    return d


def tile(cache, z, x, y, offline, stats):
    p = os.path.join(cache, str(z), str(y), f"{x}.webp")
    if os.path.exists(p):
        stats["cached"] += 1
    elif offline:
        return None
    else:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        time.sleep(0.2)
        try:
            req = urllib.request.Request(URL.format(z=z, x=x, y=y), headers={"User-Agent": UA})
            data = urllib.request.urlopen(req, timeout=30).read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                open(p + ".missing", "w").close()
                stats["missing"] += 1
                return None
            raise
        open(p, "wb").write(data)
        stats["fetched"] += 1
    if os.path.exists(p + ".missing"):
        return None
    try:
        return Image.open(p).convert("RGB")
    except Exception:
        return None


def mosaic(cache, z, x0, y0, x1, y1, offline, stats):
    """Tiles x0..x1, y0..y1 (inclusive) at zoom z -> image and world bounds in metres."""
    im = Image.new("RGB", ((x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256), SEA)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            t = tile(cache, z, x, y, offline, stats)
            if t is not None:
                im.paste(t.resize((256, 256)) if t.size != (256, 256) else t, ((x - x0) * 256, (y - y0) * 256))
    # the tiles are black outside the rendered world: paint the black that touches the image edge as sea (keeps pits black)
    a = np.asarray(im).copy()
    black = a.max(axis=2) < 16
    lab, _ = ndimage.label(black)
    edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    a[np.isin(lab, edge[edge > 0])] = SEA
    im = Image.fromarray(a)
    s = SIZE / 2 ** z
    return im, {"west": (MIN_X + x0 * s) / 100, "east": (MIN_X + (x1 + 1) * s) / 100, "north": (MIN_Y + y0 * s) / 100, "south": (MIN_Y + (y1 + 1) * s) / 100}


def main(argv):
    out = argv[1]
    os.makedirs(out, exist_ok=True)
    cache = opt(argv, "--cache", os.path.join(ROOT, "downloads/map-tiles/terrain"))
    offline = "--offline" in argv
    z = int(opt(argv, "--zoom", "4"))
    stats = {"fetched": 0, "cached": 0, "missing": 0}
    n = 2 ** z - 1
    im, b = mosaic(cache, z, 0, 0, n, n, offline, stats)
    im.save(os.path.join(out, "tex-world.jpg"), quality=88)
    meta = {"source": "satisfactoryinteractivemap.com terrain tiles (game-derived imagery, content (c) Coffee Stain Studios; personal use)",
            "world": {"image": "tex-world.jpg", "zoom": z, **b}}
    if opt(argv, "--patch", None):
        pz = int(opt(argv, "--patch-zoom", "5"))
        x0m, y0m, x1m, y1m = (float(v) for v in opt(argv, "--patch", "").split(","))
        s = SIZE / 2 ** pz / 100
        tx = lambda xm: min(2 ** pz - 1, max(0, math.floor((xm - MIN_X / 100) / s)))
        ty = lambda ym: min(2 ** pz - 1, max(0, math.floor((ym - MIN_Y / 100) / s)))
        im, b = mosaic(cache, pz, tx(x0m), ty(y0m), tx(x1m), ty(y1m), offline, stats)
        if max(im.size) > 4096:   # the largest texture every WebGL device takes
            k = 4096 / max(im.size)
            im = im.resize((round(im.size[0] * k), round(im.size[1] * k)), Image.LANCZOS)
        im.save(os.path.join(out, "tex-base.jpg"), quality=90)
        meta["base"] = {"image": "tex-base.jpg", "zoom": pz, **b, "px": list(im.size)}
    json.dump(meta, open(os.path.join(out, "tiles.json"), "w"), indent=1)
    print(json.dumps({"tiles": stats, "world": meta["world"]["zoom"], "base": meta.get("base", {}).get("px")}))


if __name__ == "__main__":
    main(sys.argv)
