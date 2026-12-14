"""Offline Satisfactory terrain routing in Unreal centimetres.

Install once with: python terrain_route.py /tmp/al-survey
SATISFACTORY_TERRAIN_CACHE overrides the cache *file* for both installation and use.
Only installation needs Pillow. Runtime uses NumPy and the installed raster.
"""

from __future__ import annotations

import argparse
import heapq
import math
import os
import tempfile
import zipfile
from functools import lru_cache
from pathlib import Path

import numpy as np

WEST_M, NORTH_M, SPAN_M = -3247.0, -3750.0, 7500.0
CACHE_VERSION = 1
MAX_EXPANSIONS = 300_000
# Maximum rise/run, field-block radius (m), maximum waypoint spacing (m).
PROFILES = {"foot": (0.80, 4.0, 75.0), "vehicle": (0.36, 8.0, 100.0)}
# Cardinal flags followed by diagonals, in opposing pairs.
E, W, S, N, SE, NW, SW, NE = (1 << i for i in range(8))
SQRT2 = math.sqrt(2)
DIRECTIONS = (
    (1, 0, E),
    (-1, 0, W),
    (0, 1, S),
    (0, -1, N),
    (1, 1, SE),
    (-1, -1, NW),
    (-1, 1, SW),
    (1, -1, NE),
)


def cache_path():
    override = os.environ.get("SATISFACTORY_TERRAIN_CACHE")
    if override:
        return Path(override).expanduser()
    home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return home / "satisfactory-pilot" / "terrain-v1.npz"


def _land_mask(height, rgb):
    rgb = np.asarray(rgb, dtype=np.int16)
    red, green, blue = rgb.transpose(2, 0, 1)
    water = (blue > red + 18) & (green > red + 14)
    # The survey art also uses dark, nearly neutral pixels for ocean and map void.
    return np.isfinite(height) & (rgb.max(axis=2) > 46) & ~water


def install(source, destination=None):
    """Atomically build a reusable cache from co-registered height.npy and art.png."""
    from PIL import Image

    source = Path(source)
    dest = Path(destination) if destination else cache_path()
    height = np.asarray(
        np.load(source / "height.npy", allow_pickle=False), dtype=np.float32
    )
    with Image.open(source / "art.png") as art:
        rgb = np.asarray(art.convert("RGB"))
    if height.shape != (2048, 2048) or rgb.shape[:2] != height.shape:
        raise ValueError("Expected matching 2048 × 2048 height and map-art rasters")
    land = _land_mask(height, rgb)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
        try:
            np.savez_compressed(tmp, version=CACHE_VERSION, height=height, land=land)
            tmp.flush()
            os.fsync(tmp.fileno())
            os.replace(tmp.name, dest)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    return dest


def _point(value):
    try:
        result = tuple(float(value[k]) for k in ("x", "y", "z"))
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        raise ValueError("Expected numeric x, y and z in centimetres") from exc
    if not all(map(math.isfinite, result)):
        raise ValueError("Non-finite XYZ coordinate")
    return result


def _edges(height, land, cell_m, grade):
    """Eight directed bit flags per cell. A diagonal must also pass both L-shaped crossings."""
    limit = cell_m * grade
    east = (
        land[:, :-1] & land[:, 1:] & (np.abs(height[:, :-1] - height[:, 1:]) <= limit)
    )
    south = land[:-1] & land[1:] & (np.abs(height[:-1] - height[1:]) <= limit)
    square = east[:-1] & east[1:] & south[:, :-1] & south[:, 1:]
    se = square & (np.abs(height[:-1, :-1] - height[1:, 1:]) <= limit * SQRT2)
    sw = square & (np.abs(height[:-1, 1:] - height[1:, :-1]) <= limit * SQRT2)
    edges = np.zeros(height.shape, dtype=np.uint8)
    for view, mask, bit in (
        (edges[:, :-1], east, E),
        (edges[:, 1:], east, W),
        (edges[:-1], south, S),
        (edges[1:], south, N),
        (edges[:-1, :-1], se, SE),
        (edges[1:, 1:], se, NW),
        (edges[:-1, 1:], sw, SW),
        (edges[1:, :-1], sw, NE),
    ):
        view[mask] |= bit
    return edges


class _Raster:
    def __init__(self, height, land):
        if (
            height.ndim != 2
            or height.shape != land.shape
            or not height.size
            or height.shape[0] != height.shape[1]
            or land.dtype != bool
        ):
            raise ValueError("Malformed terrain cache dimensions")
        self.height = height
        self.land = land
        self.size = height.shape[0]
        self.cell_m = SPAN_M / self.size
        self.base_graph = {}

    def grid(self, xyz):
        return (
            (xyz[0] / 100 - WEST_M) / self.cell_m,
            (xyz[1] / 100 - NORTH_M) / self.cell_m,
        )

    def waypoint(self, i):
        y, x = divmod(i, self.size)
        return {
            "x": (WEST_M + (x + 0.5) * self.cell_m) * 100,
            "y": (NORTH_M + (y + 0.5) * self.cell_m) * 100,
            "z": float(self.height[y, x]) * 100,
        }

    def graph(self, mode, blocks):
        grade, radius, _ = PROFILES[mode]
        land = self.land
        if not blocks and mode in self.base_graph:
            return self.base_graph[mode]
        if blocks:
            land = land.copy()
            radius /= self.cell_m
            for point in blocks:
                x, y = self.grid(point)
                # Remove every cell whose footprint touches the requested exclusion disc.
                x0, x1 = (
                    max(0, math.floor(x - radius) - 1),
                    min(self.size, math.ceil(x + radius) + 1),
                )
                y0, y1 = (
                    max(0, math.floor(y - radius) - 1),
                    min(self.size, math.ceil(y + radius) + 1),
                )
                if x1 <= x0 or y1 <= y0:
                    continue
                dx = np.maximum(np.abs(np.arange(x0, x1) + 0.5 - x) - 0.5, 0)
                dy = np.maximum(np.abs(np.arange(y0, y1) + 0.5 - y) - 0.5, 0)
                land[y0:y1, x0:x1] &= dx**2 + dy[:, None] ** 2 > radius**2
        graph = land, _edges(self.height, land, self.cell_m, grade)
        if not blocks:
            self.base_graph[mode] = graph
        return graph


@lru_cache(maxsize=1)
def _load(path, inode, mtime_ns, size):
    with np.load(path, allow_pickle=False) as f:
        if int(f["version"]) != CACHE_VERSION:
            raise ValueError("Unsupported terrain cache version")
        return _Raster(f["height"], f["land"])


def _search(edges, src, dst):
    """Bounded weighted A* in native raster cells. Cost uses horizontal cell distance."""
    n = edges.shape[1]
    flags = memoryview(edges).cast("B")
    if src == dst:
        return [src]
    # Search from both ends so an isolated summit fails quickly in either direction.
    endpoints = (src, dst)
    targets = (divmod(dst, n), divmod(src, n))
    best = [{src: 0.0}, {dst: 0.0}]
    parents = [{}, {}]
    queues = [[(0.0, 0.0, src)], [(0.0, 0.0, dst)]]
    moves = [
        (dy * n + dx, dx, dy, bit, SQRT2 if dx and dy else 1.0)
        for dx, dy, bit in DIRECTIONS
    ]
    side, count = 0, 0
    while queues[0] and queues[1]:
        queue = queues[side]
        _, cost, i = heapq.heappop(queue)
        if cost != best[side][i]:
            continue
        if i in best[1 - side]:
            halves = []
            for k in (0, 1):
                chain = [i]
                while chain[-1] != endpoints[k]:
                    chain.append(parents[k][chain[-1]])
                halves.append(chain)
            return halves[0][::-1] + halves[1][1:]
        count += 1
        if count > MAX_EXPANSIONS:
            raise ValueError(
                f"Terrain route search exceeded {MAX_EXPANSIONS} expansions"
            )
        y, x = divmod(i, n)
        gy, gx = targets[side]
        mask = flags[i]
        for offset, dx, dy, bit, step in moves:
            if not mask & bit:
                continue
            j, new = i + offset, cost + step
            if new < best[side].get(j, math.inf):
                parents[side][j], best[side][j] = i, new
                gap_x, gap_y = abs(x + dx - gx), abs(y + dy - gy)
                remaining = max(gap_x, gap_y) + (SQRT2 - 1) * min(gap_x, gap_y)
                heapq.heappush(queue, (new + 1.18 * remaining, new, j))
        side = 1 - side
    raise ValueError("No traversable terrain route between endpoints")


_STEPS = {(x, y): bit for x, y, bit in DIRECTIONS}


def _visible(edges, a, b):
    """Check each crossed raster edge, including corner crossings of a straight segment."""
    x, y = map(math.floor, a)
    gx, gy = map(math.floor, b)
    dx, dy = b[0] - a[0], b[1] - a[1]
    sx, sy = (1 if dx > 0 else -1), (1 if dy > 0 else -1)
    step_x = 1 / abs(dx) if dx else math.inf
    step_y = 1 / abs(dy) if dy else math.inf
    tx = abs((x + (sx > 0) - a[0]) / dx) if dx else math.inf
    ty = abs((y + (sy > 0) - a[1]) / dy) if dy else math.inf
    while (x, y) != (gx, gy):
        # Do not step beyond an endpoint that lies exactly on a grid edge.
        cross_x = x != gx and (y == gy or tx <= ty + 1e-12)
        cross_y = y != gy and (x == gx or ty <= tx + 1e-12)
        ix, iy = sx * cross_x, sy * cross_y
        if not edges[y, x] & _STEPS[ix, iy]:
            return False
        x, y = x + ix, y + iy
        if ix:
            tx += step_x
        if iy:
            ty += step_y
    return True


def _plan(raster, start, goal, mode, blocks):
    a, b = raster.grid(start), raster.grid(goal)
    land, edges = raster.graph(mode, blocks)
    n = raster.size
    for label, (x, y) in (("start", a), ("goal", b)):
        if not (0 <= x < n and 0 <= y < n):
            raise ValueError(f"{label} outside terrain raster")
        if not land[int(y), int(x)]:
            raise ValueError(f"{label} in water, void or field exclusion")
    src, dst = int(a[1]) * n + int(a[0]), int(b[1]) * n + int(b[0])
    chain = _search(edges, src, dst)
    # Keep exact endpoints plus cell centers, so each original A* step is a valid fallback.
    vertices = [a] + [(i % n + 0.5, i // n + 0.5) for i in chain] + [b]
    i, last = 0, len(vertices) - 1
    out = []
    span = PROFILES[mode][2] / raster.cell_m
    while i < last:
        j = i + 1
        while (
            j < last
            and math.dist(vertices[i], vertices[j + 1]) <= span
            and _visible(edges, vertices[i], vertices[j + 1])
        ):
            j += 1
        if j == last:
            out.append(dict(zip(("x", "y", "z"), goal)))
        else:
            out.append(raster.waypoint(chain[j - 1]))
        i = j
    return out


def plan(start_cm, goal_cm, mode="foot", avoid=()):
    """Return intermediate ground waypoints then exact goal XYZ, all in Unreal cm.

    The start is omitted. Supply 'foot' or 'vehicle' and an iterable of finite
    XYZ dictionaries for local obstacles. Each obstacle excludes an XY disc
    (4 m on foot, 8 m in a vehicle) at every elevation. Endpoint Z is preserved
    for the caller's final approach. This surface model cannot resolve bridges,
    caves, structures or pawn clearance. ValueError means invalid endpoints,
    missing/invalid cache, blocked terrain, or exhausted search budget.
    """
    if mode not in PROFILES:
        raise ValueError("Terrain route mode must be 'foot' or 'vehicle'")
    start, goal = _point(start_cm), _point(goal_cm)
    blocks = [_point(p) for p in avoid]
    path = cache_path()
    try:
        stat = path.stat()
        raster = _load(path, stat.st_ino, stat.st_mtime_ns, stat.st_size)
    except (OSError, KeyError, EOFError, zipfile.BadZipFile) as exc:
        raise ValueError(
            f"Cannot read terrain cache at {path}; run terrain_route.py to install it"
        ) from exc
    return _plan(raster, start, goal, mode, blocks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Install the pilot terrain cache")
    parser.add_argument(
        "source", type=Path, help="directory containing height.npy and art.png"
    )
    parser.add_argument("--output", type=Path, help="override destination cache file")
    args = parser.parse_args()
    print(install(args.source, args.output))
