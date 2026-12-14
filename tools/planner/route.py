"""Routes across the save's terrain for rails, roads and long belts (docs/18): the shortest path that can be built.

A route may stand above the ground (foundations, pillars, bridges) but never below it: the terrain cannot be dug. Its
grade is limited (rail 10 %, road 15 %). The search is A* on a grid over (cell, length so far): climbing from the low
end, a cell is open only when the most the route can have climbed by then (z_low + grade x length) clears the ground
there, so a steep rise makes the route longer (curves, ramps along the slope) instead of cutting into the hill. The
save's buildings block a cell; belts, pipes, rails and hypertubes can be crossed at a cost (a flyover or a bridge). The
profile then hugs the ground within the grade: the lowest line from end to end that clears it.
Approximate: the terrain is interpolated (ground.py); check the route in the game.

Usage (a check): python3 -I route.py <viewer-run> x1,y1,z1 x2,y2,z2 [--grade 0.10] [--cell 8]
"""
import heapq
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ground as GR  # noqa: E402

MOVES = [(1, 0), (0, 1), (-1, 0), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1),
         (2, 1), (1, 2), (-1, 2), (-2, 1), (-2, -1), (-1, -2), (1, -2), (2, -1)]


def route(G, a, b, grade=0.10, clear=1.0, cell=8.0, margin=300.0, free_r=40.0, cross_cost=120.0, max_len=None, radius=40.0,
          a_dir=None, b_dir=None, lead=48.0, boxes=(), lines=(), depth_cost=0.0, gap=80.0, via=()):
    """a_dir, b_dir: the route leaves a (and enters b) straight along this direction for lead metres: a turnout leaves
    the line along its tangent, and a siding is entered along its axis. boxes: the plan's own sites [(x0, y0, x1, y1)],
    blocked like the save's buildings; lines: the plan's own rails and belts [(label, [[x, y], ...])], crossed at a cost
    like the save's. Every crossing is listed (crossList: what, where) so a bridge or a flyover can be planned there.
    depth_cost: how much a metre over a gorge (a valley narrower than 2 x gap, filled by a grey closing) costs, per 10 m of
    its depth past 6 m: a road then goes round a gorge when the way round is short, and bridges it otherwise.
    via: waypoints [[x, y], ...] the route passes in order (a spur's sweep that the cell search alone would not find);
    each leg is searched on its own, and the whole route is then smoothed and fitted as one."""
    if via:
        a, b = [float(v) for v in a], [float(v) for v in b]
        a1 = [a[0] + a_dir[0] * lead, a[1] + a_dir[1] * lead, a[2]] if a_dir is not None else a
        b1 = [b[0] + b_dir[0] * lead, b[1] + b_dir[1] * lead, b[2]] if b_dir is not None else b
        stops = [a1] + [[float(v[0]), float(v[1])] for v in via] + [b1]
        run = [0.0]
        for p, q in zip(stops, stops[1:]):
            run.append(run[-1] + math.dist(p[:2], q[:2]))
        stops = [stops[0]] + [[p[0], p[1], a1[2] + (b1[2] - a1[2]) * run[k + 1] / run[-1]] for k, p in enumerate(stops[1:-1])] + [stops[-1]]
        pts, nc, cl = ([a[:2]] if a_dir is not None else []), 0, []
        for p, q in zip(stops, stops[1:]):
            # each leg at the grade, else at twice it (the via's height is only a guess); the whole route is fitted at the true grade below
            for g_leg in (grade, grade * 2.0):
                r = route(G, p, q, g_leg, clear, cell, margin, free_r, cross_cost, max_len, radius, boxes=boxes, lines=lines, depth_cost=depth_cost, gap=gap)
                if "points" in r:
                    break
            if "points" not in r:
                return {"error": f"via ({p[0]:.0f}, {p[1]:.0f}) -> ({q[0]:.0f}, {q[1]:.0f}): {r['error']}"}
            leg = [x[:2] for x in r["points"]]
            pts += leg[1:] if pts and math.dist(pts[-1], leg[0]) < 1e-6 else leg
            nc += r.get("crossings", 0); cl += r.get("crossList", [])
        pts += [b[:2]] if b_dir is not None else []
        prof = smooth(G, pts, a[2], b[2], grade, clear, cell, radius)
        return summary(prof, a, b, grade, nc, cl)
    if a_dir is not None or b_dir is not None:
        a, b = [float(v) for v in a], [float(v) for v in b]
        a1 = [a[0] + a_dir[0] * lead, a[1] + a_dir[1] * lead, a[2]] if a_dir is not None else a
        b1 = [b[0] + b_dir[0] * lead, b[1] + b_dir[1] * lead, b[2]] if b_dir is not None else b
        r = route(G, a1, b1, grade, clear, cell, margin, free_r, cross_cost, max_len, radius, boxes=boxes, lines=lines,
                  depth_cost=depth_cost, gap=gap)
        if "points" not in r:
            return r
        pts = [p[:2] for p in r["points"]]
        pts = ([a[:2]] if a_dir is not None else []) + pts + ([b[:2]] if b_dir is not None else [])
        prof = smooth(G, pts, a[2], b[2], grade, clear, cell, radius)
        return summary(prof, a, b, grade, r.get("crossings", 0), r.get("crossList", []))
    """Shortest buildable route from a to b (world x, y, z). Returns {points: [[x, y, z, ground]], lengthM, ...} or
    {error}. free_r: no obstacles this close to either end (a spur joins the line it leaves). radius: the curves are
    rounded to this radius where the straights allow it (minRadiusM reports the tightest)."""
    a, b = [float(v) for v in a], [float(v) for v in b]
    flip = a[2] > b[2]
    lo, hi = (b, a) if flip else (a, b)   # search from the low end, climbing
    x0, x1 = min(a[0], b[0]) - margin, max(a[0], b[0]) + margin
    y0, y1 = min(a[1], b[1]) - margin, max(a[1], b[1]) + margin
    nx, ny = int((x1 - x0) / cell) + 1, int((y1 - y0) / cell) + 1
    X, Y = np.meshgrid(x0 + np.arange(nx) * cell, y0 + np.arange(ny) * cell, indexing="ij")
    Z = G.z(X.ravel(), Y.ravel()).reshape(nx, ny)
    pen = np.ones((nx, ny))
    if depth_cost > 0:                      # gorges: depth under the grey closing (valleys narrower than 2 x gap filled)
        from scipy.ndimage import grey_closing
        k = 2 * int(math.ceil(gap / cell)) + 1
        D = grey_closing(Z, size=(k, k)) - Z
        pen += depth_cost * np.clip(D - 6.0, 0.0, None) / 10.0
    blocked = np.zeros((nx, ny), bool)
    cross = np.zeros((nx, ny), bool)
    lab = {}                                # crossed cell -> what is there (the save's belt, rail, ... or the plan's line)
    near_end = lambda px, py: math.hypot(px - a[0], py - a[1]) < free_r or math.hypot(px - b[0], py - b[1]) < free_r
    for bx, by, bz, label, r in G.buildings:
        if not (x0 <= bx <= x1 and y0 <= by <= y1) or near_end(bx, by):
            continue
        i, j = int(round((bx - x0) / cell)), int(round((by - y0) / cell))
        rr = max(1, int(math.ceil((r + 3.0) / cell)))
        if label in ("Conveyor Belt", "Pipeline", "Railway", "Hypertube"):
            cross[max(0, i - rr):i + rr + 1, max(0, j - rr):j + rr + 1] = True
            for u in range(max(0, i - rr), min(nx, i + rr + 1)):
                for v in range(max(0, j - rr), min(ny, j + rr + 1)):
                    lab.setdefault((u, v), f"the save's {label.lower()}")
        else:
            blocked[max(0, i - rr):i + rr + 1, max(0, j - rr):j + rr + 1] = True
    for bx0, by0, bx1, by1 in boxes:          # the plan's sites
        i0, i1 = max(0, int(math.floor((min(bx0, bx1) - x0) / cell))), min(nx - 1, int(math.ceil((max(bx0, bx1) - x0) / cell)))
        j0, j1 = max(0, int(math.floor((min(by0, by1) - y0) / cell))), min(ny - 1, int(math.ceil((max(by0, by1) - y0) / cell)))
        if i0 <= i1 and j0 <= j1:
            blocked[i0:i1 + 1, j0:j1 + 1] = True
    for label, pl in lines:                   # the plan's rails and belts: densified, a cell either side
        for (px, py), (qx, qy) in zip(pl, pl[1:]):
            n = max(1, int(math.ceil(math.hypot(qx - px, qy - py) / (cell / 2))))
            for k in range(n + 1):
                x_, y_ = px + (qx - px) * k / n, py + (qy - py) * k / n
                if near_end(x_, y_):
                    continue
                i, j = int(round((x_ - x0) / cell)), int(round((y_ - y0) / cell))
                for u in range(max(0, i - 1), min(nx, i + 2)):
                    for v in range(max(0, j - 1), min(ny, j + 2)):
                        cross[u, v] = True
                        lab[(u, v)] = label
    for lx, ly, _ in G.lakes:
        if x0 - 80 <= lx <= x1 + 80 and y0 - 80 <= ly <= y1 + 80:
            i, j = int(round((lx - x0) / cell)), int(round((ly - y0) / cell))
            rr = int(60 / cell)
            blocked[max(0, i - rr):i + rr + 1, max(0, j - rr):j + rr + 1] = True
    ij = lambda p: (min(nx - 1, max(0, int(round((p[0] - x0) / cell)))), min(ny - 1, max(0, int(round((p[1] - y0) / cell)))))
    s0, s1 = ij(lo), ij(hi)
    blocked[s0] = blocked[s1] = False        # the ends may sit on the edge of a blocked site (a hub's wall, its road exit)
    dz = hi[2] - lo[2]
    smin = dz / grade                       # a route shorter than this cannot climb dz
    K = max(1, int(math.ceil(smin / (2 * cell))))
    kb = lambda s: min(K, int(s / (2 * cell)))
    budget = lambda s: lo[2] + grade * s    # the most the route can have climbed after s metres
    hx, hy = hi[0], hi[1]
    hfun = lambda i, j, s: max(math.hypot(x0 + i * cell - hx, y0 + j * cell - hy), smin - s)
    best = {(s0[0], s0[1], 0): 0.0}
    prev = {}
    pq = [(hfun(*s0, 0.0), 0.0, s0[0], s0[1], 0)]
    goal = None
    limit = max_len or 4.0 * (math.hypot(b[0] - a[0], b[1] - a[1]) + smin) + 400.0
    while pq:
        f, s, i, j, k = heapq.heappop(pq)
        if s > best.get((i, j, k), 1e18) + 1e-9:
            continue
        if (i, j) == s1 and s + 1e-6 >= smin - cell:
            goal = (i, j, k); break
        for di, dj in MOVES:
            u, v = i + di, j + dj
            if not (0 <= u < nx and 0 <= v < ny) or blocked[u, v]:
                continue
            d = cell * math.hypot(di, dj)
            s2 = s + d
            if s2 > limit or Z[u, v] + clear > budget(s2) + 1e-6 and (u, v) != s1:
                continue
            c = d * 0.5 * (pen[i, j] + pen[u, v]) + (cross_cost if cross[u, v] and not cross[i, j] else 0.0)
            k2 = kb(s2)
            key = (u, v, k2)
            g2 = best[(i, j, k)] + c
            if g2 < best.get(key, 1e18) - 1e-9:
                best[key] = g2; prev[key] = (i, j, k)
                heapq.heappush(pq, (g2 + hfun(u, v, s2), s2, u, v, k2))
    if goal is None:
        return {"error": f"no buildable route at {grade:.0%} between ({a[0]:.0f}, {a[1]:.0f}, {a[2]:.0f}) and ({b[0]:.0f}, {b[1]:.0f}, {b[2]:.0f}) "
                         f"(climb {dz:.0f} m needs at least {smin:.0f} m of route)"}
    cells, key = [], goal
    while key in prev:
        cells.append(key[:2]); key = prev[key]
    cells.append(key[:2])
    cells.reverse()
    pts = [[lo[0], lo[1]]] + [[x0 + i * cell, y0 + j * cell] for i, j in cells[1:-1]] + [[hi[0], hi[1]]]
    prof = smooth(G, pts, lo[2], hi[2], grade, clear, cell, radius)
    if flip:
        prof = prof[::-1]
    crossings = sum(1 for p, q in zip(prof, prof[1:]) if cross[ij(q)] and not cross[ij(p)])
    clist, last = [], None
    for p in prof:                              # each new thing the route passes over (or under), once per crossing
        w = lab.get(ij(p)) if cross[ij(p)] else None
        if w and w != last:
            clist.append({"with": w, "at": [round(p[0], 1), round(p[1], 1), round(p[2], 1)]})
        last = w
    return summary(prof, a, b, grade, crossings, clist)


def alignment(G, a, b, bends, grade, radius, boxes=()):
    """An explicit centreline, with a fitted vertical profile and surveyed crossings.

    Unlike via points the bends are tangent intersections. Sample at 1 m before
    reporting grade, cover or radius. Leave tie-ins for field verification.
    """
    corners = [a[:2], *bends, b[:2]]
    if any(len(p) != 2 or not all(math.isfinite(v) for v in p) for p in corners):
        raise ValueError("Expected finite XY pairs for a rail alignment")
    if any(math.dist(p, q) < 1 for p, q in zip(corners, corners[1:])):
        raise ValueError("Coincident rail alignment bends")
    prof = profile(G, densify(fillet(corners, radius), 1.0), a[2], b[2], grade, 1.5)
    xy = np.asarray(prof)[:, :2]
    x, y = xy.T
    for x0, y0, x1, y1 in boxes:
        if np.any((x >= x0) & (x <= x1) & (y >= y0) & (y <= y1)):
            raise ValueError("Rail alignment intersects a reserved pad")
    hits = []
    for bx, by, bz, label, r in G.buildings:
        d = (x - bx)**2 + (y - by)**2
        k = int(d.argmin())
        if d[k] <= (r + 4)**2 and min(k, len(x) - k - 1) > 35:
            hits.append((k, label, round(prof[k][2] - bz, 1)))
    # Adjacent samples of the same crossing form one field check.
    crossings, last = [], {}
    for k, label, dz in sorted(hits):
        if label not in last or k - last[label][0] > 16:
            crossings.append({})
            last[label] = (k, crossings[-1])
        row = last[label][1]
        if not row or abs(dz) < abs(row["heightDifferenceM"]):
            row.update({"with": label, "at": [round(v, 1) for v in prof[k][:3]], "heightDifferenceM": dz})
        last[label] = (k, row)
    return summary(prof, a, b, grade, len(crossings), crossings)


def summary(prof, a, b, grade, crossings, clist=()):
    xs = [p[:2] for p in prof]
    L = sum(math.dist(p, q) for p, q in zip(xs, xs[1:]))
    over = [p[2] - p[3] for p in prof]
    steep = max(abs(q[2] - p[2]) / max(1e-6, math.dist(p[:2], q[:2])) for p, q in zip(prof, prof[1:]))
    return {"points": [[round(v, 1) for v in p] for p in prof], "lengthM": round(L, 1), "straightM": round(math.hypot(b[0] - a[0], b[1] - a[1]), 1),
            "climbM": round(b[2] - a[2], 1), "grade": round(abs(b[2] - a[2]) / max(L, 1e-6), 3), "gradeMax": grade,
            "maxAboveGroundM": round(max(over), 1), "aboveGround8mM": round(sum(math.dist(p[:2], q[:2]) for p, q in zip(prof, prof[1:]) if (p[2] - p[3]) > 8), 0),
            "crossings": crossings, "crossList": list(clist), "minRadiusM": min_radius(xs), "steepestGrade": round(steep, 3),
            "minClearM": round(min(o for o in over[1:-1]) if len(over) > 2 else 0.0, 1),
            "note": "approximate terrain; the route stands on foundations or pillars where it is above the ground"}


def smooth(G, pts, za, zb, grade, clear, cell, radius):
    """The cells' path simplified, its corners rounded and its profile fitted. A coarse simplification can cut a corner
    into a hill, so a finer one is tried when the coarse route dips below the ground."""
    best = None
    for tol in (cell * 2.0, cell, cell * 0.5):
        prof = profile(G, densify(fillet(simplify(pts, tol), radius), cell), za, zb, grade, clear)
        dip = min((p[2] - p[3] for p in prof[1:-1]), default=0.0)
        if best is None or dip > best[0] + 0.05:
            best = (dip, prof)
        if dip >= -0.5:
            break
    return best[1]


def simplify(pts, tol):
    """Douglas-Peucker."""
    if len(pts) < 3:
        return pts
    a, b = np.array(pts[0]), np.array(pts[-1])
    ab = b - a
    n = np.linalg.norm(ab) or 1e-9
    d = [abs(ab[0] * (p[1] - a[1]) - ab[1] * (p[0] - a[0])) / n for p in pts[1:-1]]
    k = int(np.argmax(d)) + 1
    if d[k - 1] > tol:
        return simplify(pts[:k + 1], tol)[:-1] + simplify(pts[k:], tol)
    return [pts[0], pts[-1]]


def fillet(pts, R, step=4.0):
    """Round every corner with an arc of radius R, smaller where the straights on either side are too short (each corner
    may use half of each straight)."""
    if len(pts) < 3:
        return pts
    out = [pts[0]]
    for k in range(1, len(pts) - 1):
        p, q, t = np.array(pts[k - 1], float), np.array(pts[k], float), np.array(pts[k + 1], float)
        u, v = p - q, t - q
        lu, lv = np.linalg.norm(u), np.linalg.norm(v)
        if lu < 1e-6 or lv < 1e-6:
            continue
        u, v = u / lu, v / lv
        ang = math.acos(max(-1.0, min(1.0, float(u @ v))))     # interior angle at q
        turn = math.pi - ang
        if turn < 1e-3 or ang < 1e-3:              # straight on, or a reversal (a degenerate cell path): no arc
            out.append(pts[k]); continue
        tan_len = min(R / math.tan(ang / 2), lu / 2, lv / 2)
        r = tan_len * math.tan(ang / 2)
        a0, a1 = q + u * tan_len, q + v * tan_len
        bis = u + v; bis /= np.linalg.norm(bis)
        c = q + bis * (r / math.sin(ang / 2))
        th0, th1 = math.atan2(*(a0 - c)[::-1]), math.atan2(*(a1 - c)[::-1])
        dth = (th1 - th0 + math.pi) % (2 * math.pi) - math.pi
        n = max(2, int(math.ceil(abs(dth) * r / step)))
        out += [[float(c[0] + r * math.cos(th0 + dth * i / n)), float(c[1] + r * math.sin(th0 + dth * i / n))] for i in range(n + 1)]
    out.append(pts[-1])
    return out


def densify(pts, step):
    out = [pts[0]]
    for p, q in zip(pts, pts[1:]):
        n = max(1, int(math.ceil(math.dist(p, q) / step)))
        out += [[p[0] + (q[0] - p[0]) * t / n, p[1] + (q[1] - p[1]) * t / n] for t in range(1, n + 1)]
    return out


def profile(G, pts, za, zb, grade, clear):
    """Lowest line from za to zb, within the grade, that clears the ground: the ground lifted by its slope-limited
    envelope, between the ends' cones. Points [x, y, z, ground]."""
    g = G.z([p[0] for p in pts], [p[1] for p in pts])
    s = np.concatenate([[0.0], np.cumsum([math.dist(p, q) for p, q in zip(pts, pts[1:])])])
    S = s[-1]
    need = g + clear
    env = need.copy()
    for k in range(1, len(s)):            # forward and backward passes: z >= need(t) - grade |s - t|
        env[k] = max(env[k], env[k - 1] - grade * (s[k] - s[k - 1]))
    for k in range(len(s) - 2, -1, -1):
        env[k] = max(env[k], env[k + 1] - grade * (s[k + 1] - s[k]))
    z = np.maximum(env, np.maximum(za - grade * s, zb - grade * (S - s)))
    z = np.minimum(z, np.minimum(za + grade * s, zb + grade * (S - s)))
    z[0], z[-1] = za, zb
    return [[p[0], p[1], float(zz), float(gg)] for p, zz, gg in zip(pts, z, g)]


def min_radius(xs, span=3):
    """Tightest turn along the polyline (m): the circle through points span apart (densified at a few metres)."""
    r = 1e9
    for k in range(span, len(xs) - span):
        p, q, t = np.array(xs[k - span]), np.array(xs[k]), np.array(xs[k + span])
        a, b, c = np.linalg.norm(q - p), np.linalg.norm(t - q), np.linalg.norm(t - p)
        area2 = abs((q[0] - p[0]) * (t[1] - p[1]) - (q[1] - p[1]) * (t[0] - p[0]))
        if area2 > 1e-6:
            r = min(r, a * b * c / (2 * area2))
    return round(float(r), 1) if r < 1e9 else None


if __name__ == "__main__":
    G = GR.Ground(sys.argv[1])
    a = [float(v) for v in sys.argv[2].split(",")]
    b = [float(v) for v in sys.argv[3].split(",")]
    grade = float(sys.argv[sys.argv.index("--grade") + 1]) if "--grade" in sys.argv else 0.10
    cell = float(sys.argv[sys.argv.index("--cell") + 1]) if "--cell" in sys.argv else 8.0
    r = route(G, a, b, grade=grade, cell=cell)
    if "--json" in sys.argv:
        print(json.dumps(r)); sys.exit(0)
    if "points" in r:
        pts = r.pop("points")
        r["n"] = len(pts); r["first"] = pts[:3]; r["last"] = pts[-3:]
    print(json.dumps(r, indent=1))
