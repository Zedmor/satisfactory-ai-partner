#!/usr/bin/env python3
"""CAD drawing set for a factory layout model (the JSON written by layout.py).

Usage: python3 -I cad.py <layout.json> <outDir> [--review review.json] [--date YYYY-MM-DD] [--only ga-L1,keyplan,pfd,model]
       python3 -I cad.py --masterplan <masterplan.json> <outDir> [--date YYYY-MM-DD]
  --date defaults to meta.date, else the layout file's modification date (keeps reruns identical).
  --only (development aid) builds just the named sheets.
  Facility models (docs/12 section 3: power plant, storage hub, outpost; meta.facility.kind) use the first form: pipes on the
  P-PIPE-* layers, fluid nodes, rails, ports, docks, hand-placed items (dashed, PLACE BY HAND), storage / power / pipe / port /
  hand-placed schedules. No PFD for facilities without process steps.
  --masterplan writes the regional site plan (docs/12 section 4): site-plan.dxf/.png/.svg (north up, world metres), plus
  site-plan-detail-a.* when 4+ sites cluster in a small part of the base. Slab footprints come from the facility models next to
  masterplan.json (facilities/<id>/, production/<id>/layout.json) when present.

Writes into <outDir>:
  ga-<floor>.dxf/.png/.svg  general-arrangement plan per floor (frame, title block, legend, schedules, notes)
  keyplan.dxf/.png          composite-blueprint key plan: tiles per floor, placement order, couplings, placement schedule
  pfd.dxf/.png              block flow diagram: process steps by level, streams with id/item/rate/tier, stream table
  model-3d.dxf              assembled 3D building as 3DFACE boxes on the plan layers (real z = ffl + local z)
  model.obj/.mtl            the same model for Blender/FreeCAD (Z up, metres)
  model-3d.png              exploded axonometric + assembled exterior
  review.html               static review page (previews, stats, issues, gates.json, reviewer JSON)
  cad-summary.json          files, entity counts per layer, audit results, warnings (also printed as the last line)

Drafting conventions: model space is 1:1 in metres (origin = building SW corner at L1 FFL, X east, Y north; pfd.dxf is a
schematic in millimetres). Each sheet frame is drawn in model space at the sheet scale, so text heights are paper mm x
scale/1000; plot "extents" at the stated scale to get the paper sheet. Layers follow the AIA/NCS scheme (S-GRID, A-WALL,
M-EQPM, M-CONV-OVHD ...). Overhead items (all conveyors) are dashed (HIDDEN), as they sit above the plan cut plane.
The output is deterministic: same layout JSON (and date) in, same files out.
"""
import datetime
import html
import json
import math
import os
import re
import sys
import zlib
from collections import Counter, defaultdict, deque

import ezdxf
from ezdxf import colors as ecolors
from ezdxf.enums import TextEntityAlignment as TA
from ezdxf.fonts import fonts as efonts
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from mpl_toolkits.mplot3d.art3d import Poly3DCollection  # noqa: E402
from ezdxf.addons.drawing import Frontend, RenderContext  # noqa: E402
from ezdxf.addons.drawing import layout as elayout, svg as esvg  # noqa: E402
from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration, LineweightPolicy  # noqa: E402
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend  # noqa: E402

ezdxf.options.write_fixed_meta_data_for_testing = True   # no timestamps or random GUIDs in the DXF headers

PX_PER_MM = 4.0                      # preview resolution: an A2 sheet renders 2376 px wide
SHEETS = [("A2", 594, 420), ("A1", 841, 594), ("A0", 1189, 841)]
SCALES = [100, 125, 150, 200, 250, 300, 400, 500, 600, 750, 1000, 1250, 1500, 2000, 2500, 3000, 4000, 5000, 7500, 10000]
PANEL_W = 172                        # GA side panel (legend, schedules, notes, title block), paper mm
WALL_T, COL_W, LIFT, NODE, POLE_R = 0.5, 0.9, 2.0, 1.6, 0.45
CELL, PLAYER_R, POLE = 0.5, 0.4, 0.6  # walk grid, as in layout.py
RACK_Y = 2.0

STYLES = {"GA-TEXT": "Arial.ttf", "GA-NARROW": "Arial Narrow.ttf", "GA-BOLD": "Arial Bold.ttf", "GA-NBOLD": "Arial Narrow Bold.ttf"}
LINETYPES = [("CENTER", [12, -2, 2, -2], "Center ____ _ ____ _"), ("HIDDEN", [3, -1.5], "Hidden __ __ __"),
             ("PHANTOM", [12, -2, 2, -2, 2, -2], "Phantom ____ _ _ ____"), ("DASHED", [6, -2.5], "Dashed __  __"),
             ("DOT", [0.0, -1.2], "Dot . . . ."), ("DOTS", [0.5, -1.0], "Short dash - - - -")]
# name: (colour: ACI int or hex RGB, linetype, lineweight 1/100 mm, description)
LAYERS = {
    "S-GRID": ("#8c8c8c", "CENTER", 13, "Structural grid lines and grid bubbles"),
    "A-WALL": (7, "Continuous", 50, "Walls: concrete poche cut at floor level, H.L. belt openings"),
    "A-GLAZ": ("#1d8fc9", "Continuous", 25, "Glazing (window tiers above the cut plane)"),
    "A-DOOR": ("#b06d1b", "Continuous", 25, "Doors and gates with swing"),
    "A-COLS": (7, "Continuous", 35, "Columns"),
    "A-FLOR": ("#9e9e9e", "Continuous", 18, "Floor slabs and roof"),
    "A-FLOR-STRS": (7, "Continuous", 25, "Stair tower: flights, treads, landings, railings"),
    "A-AREA-ZONE": ("#7d8b99", "Continuous", 13, "Process, core, header and expansion zones"),
    "A-WALK": ("#2e9e44", "Continuous", 25, "Walk check: start, unreachable floor and machines"),
    "M-EQPM": (7, "Continuous", 35, "Process equipment (blocks with TAG/ITEM/RECIPE/CLOCK/POWER)"),
    "M-CONV-OVHD": ("#1f77b4", "HIDDEN", 35, "Overhead conveyors (above cut plane), colour = stream"),
    "M-CONV-NODE": (7, "Continuous", 18, "Splitters and mergers"),
    "M-CONV-LIFT": (7, "Continuous", 18, "Conveyor lifts at machine ports (drop / rise)"),
    "M-CONV-RISR": ("#c2185b", "Continuous", 35, "Risers in the rack and lift floor holes"),
    "E-POWR": ("#d49a00", "Continuous", 18, "Power poles and wires"),
    "A-ANNO-TEXT": (7, "Continuous", 18, "General annotation"),
    "A-ANNO-DIMS": ("#34568b", "Continuous", 18, "Dimensions"),
    "A-ANNO-SYMB": (7, "Continuous", 25, "North arrow, key marks"),
    "A-ANNO-LEGN": (7, "Continuous", 18, "Legend"),
    "A-ANNO-SCHD": (7, "Continuous", 18, "Schedules and tables"),
    "A-ANNO-NOTE": (7, "Continuous", 18, "Notes"),
    "A-ANNO-TTLB": (7, "Continuous", 35, "Drawing frame and title block"),
    "X-TILE": ("#c2185b", "PHANTOM", 50, "Composite-blueprint tile cuts and tile ids"),
    "X-CPLG": ("#e65100", "Continuous", 35, "Tile couplings to stitch (belt, lift, power)"),
    "M-PROC-EQPM": (7, "Continuous", 35, "PFD process blocks"),
    "M-PROC-FLOW": (7, "Continuous", 35, "PFD stream lines"),
    "M-PROC-IDEN": (7, "Continuous", 18, "PFD stream labels"),
    # base planning (docs/12): facilities and the regional site plan
    "M-CONV-HAND": ("#c62828", "PHANTOM", 50, "Conveyors routed by hand on site (ROUTE BY HAND, not in any blueprint), colour = item"),
    "P-PIPE-HAND": ("#1565c0", "DASHED", 35, "Pipes routed by hand on site (ROUTE BY HAND, not in any blueprint), colour = fluid"),
    "G-ANNO-WARN": ("#b26a00", "Continuous", 50, "Gate warnings drawn where they occur (gates.json next to the layout)"),
    "M-EQPM-HAND": ("#c62828", "DASHED", 35, "Hand-placed equipment, not in any blueprint (miners, extractors): PLACE BY HAND"),
    "P-PIPE-WATR": ("#1565c0", "Continuous", 35, "Water pipelines: id, rate m3/min, tier; arrows show flow"),
    "P-PIPE-FUEL": ("#8d6e63", "Continuous", 35, "Fuel and oil pipelines"),
    "P-PIPE-PROC": ("#00897b", "Continuous", 35, "Other process-fluid pipelines"),
    "P-PIPE-EQPM": ("#0d47a1", "Continuous", 25, "Pipe junctions, pumps, valves, fluid buffers"),
    "C-RAIL-TRAK": ("#4e342e", "Continuous", 35, "Railway track: station, platform and approach"),
    "X-PORT": ("#6a1b9a", "Continuous", 35, "Facility ports: where master-plan links attach (mode, rate, link id); station dock sides"),
    "C-SITE-NODE": ("#616161", "Continuous", 25, "Resource nodes (colour = item, mark = purity)"),
    "C-SITE-BLDG": (7, "Continuous", 50, "Sites: hub, outposts, power plants, factories"),
    "C-SITE-LINK": ("#455a64", "Continuous", 35, "Transport links: belt, pipe, train, truck, drone"),
    "C-SITE-GRID": ("#bdbdbd", "Continuous", 13, "World grid (100 m)"),
}
STREAM_PAL = ["#1f77b4", "#d62728", "#2ca02c", "#ff7f0e", "#9467bd", "#8c564b", "#e377c2", "#17becf", "#bcbd22",
              "#393b79", "#e6550d", "#31a354", "#7b4173", "#3182bd", "#ad494a", "#637939", "#d6616b", "#6baed6"]
MACHINE_COL = {"Smelter": "#e08a2c", "Foundry": "#b5523b", "Constructor": "#4a7fb5", "Assembler": "#5a9e4b",
               "Manufacturer": "#8e5ea2", "Refinery": "#c9a227", "Blender": "#2a9d8f", "Packager": "#6c757d",
               "Particle Accelerator": "#c2185b", "Quantum Encoder": "#5e35b1", "Converter": "#00838f"}
ROLE_COL = {"generator": "#c0392b", "extractor": "#1e88e5", "storage": "#a1887f", "station": "#ef6c00", "platform": "#8d6e63", "fluid": "#0d47a1"}
FLOOR_COL = ["#e07a5f", "#3d85c6", "#6aa84f", "#a64d79", "#d4a017", "#45818e", "#8d6e63", "#5c6bc0"]
ZONE_COL = {"process": "#eef5ea", "core": "#e6edf5", "header": "#fdf4dc", "expansion": "#f2f2f2",
            "storage": "#f4eee8", "extraction": "#eaf2fa", "dock": "#fbefe2", "intake": "#e5f1fb"}
ZONE_ORDER = ["extraction", "expansion", "core", "header", "process", "storage", "intake", "dock"]   # draw order (big pale areas first)
ZONE_TXT = {"process": "#4f7a43", "core": "#4a6582", "header": "#8a6d1f", "expansion": "#7a7a7a",
            "storage": "#6d4c41", "extraction": "#1e5f99", "dock": "#a0522d", "intake": "#1e5f99"}
AL = {"BL": TA.BOTTOM_LEFT, "BC": TA.BOTTOM_CENTER, "BR": TA.BOTTOM_RIGHT, "ML": TA.MIDDLE_LEFT, "MC": TA.MIDDLE_CENTER,
      "MR": TA.MIDDLE_RIGHT, "TL": TA.TOP_LEFT, "TC": TA.TOP_CENTER, "TR": TA.TOP_RIGHT}


# ======================================================================== small helpers
def hx(c):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


_ACI = {i: tuple(ecolors.aci2rgb(i)) for i in range(1, 250) if i != 7}


def aci(c):
    r, g, b = hx(c)
    return min(_ACI, key=lambda i: (_ACI[i][0] - r) ** 2 + (_ACI[i][1] - g) ** 2 + (_ACI[i][2] - b) ** 2)


def ca(c):
    """DXF colour attributes: ACI int as is, hex RGB as true colour plus the nearest ACI."""
    if c is None:
        return {}
    if isinstance(c, int):
        return {"color": c}
    return {"color": aci(c), "true_color": ecolors.rgb2int(hx(c))}


def tint(c, f):
    return "#%02x%02x%02x" % tuple(round(v + (255 - v) * f) for v in hx(c))


def shade_hex(c, f):
    return "#%02x%02x%02x" % tuple(round(v * f) for v in hx(c))


def fmt(v):
    v = float(v)
    return f"{v:.0f}" if abs(v - round(v)) < 0.05 else (f"{v:.1f}" if v >= 1 else f"{v:.2f}")


def pct(c):
    return f"{c * 100:.4g}%"


_FONTS = {}


def tw(s, h, style="GA-TEXT"):
    f = _FONTS.get(style)
    if f is None:
        f = _FONTS[style] = efonts.make_font(STYLES[style], 1.0)
    return f.text_width(s) * h


def tbox(s, x, y, h, al, style, rot=0.0):
    """Approximate bbox of a TEXT entity (cap height h) for label collision tests."""
    w = tw(s, h, style)
    fx = {"L": 0.0, "C": 0.5, "R": 1.0}[al[1]]
    y0, y1 = {"B": (0.0, 1.2 * h), "M": (-0.6 * h, 0.6 * h), "T": (-1.15 * h, 0.05 * h)}[al[0]]
    pts = [(-fx * w, y0), ((1 - fx) * w, y0), ((1 - fx) * w, y1), (-fx * w, y1)]
    c, sn = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    xs = [x + px * c - py * sn for px, py in pts]
    ys = [y + px * sn + py * c for px, py in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def grow(b, d):
    return (b[0] - d, b[1] - d, b[2] + d, b[3] + d)


def inside(b, r):
    return b[0] >= r[0] and b[1] >= r[1] and b[2] <= r[2] and b[3] <= r[3]


def wrap(s, wmax, h, style="GA-TEXT"):
    out, cur = [], ""
    for word in s.split():
        t = (cur + " " + word).strip()
        if cur and tw(t, h, style) > wmax:
            out.append(cur)
            cur = word
        else:
            cur = t
    if cur:
        out.append(cur)
    return out


def project_code(lay):
    p = lay["meta"].get("project") or lay["meta"].get("target") or "PRJ"
    code = "".join(w[0] for w in p.replace("-", " ").split() if w[0].isalnum()).upper()
    return (code or "PRJ")[:5]


# ======================================================================== DXF document + canvas
def new_doc(k, units=6):
    doc = ezdxf.new("R2018", setup=False, units=units)
    hd = doc.header
    hd["$MEASUREMENT"], hd["$LUNITS"], hd["$LUPREC"], hd["$AUNITS"] = 1, 2, 2, 0
    hd["$LTSCALE"], hd["$PSLTSCALE"], hd["$LWDISPLAY"], hd["$TEXTSIZE"] = 1.0, 0, 1, 2.5 * k
    for name, font in STYLES.items():
        doc.styles.add(name, font=font)
    for name, pat, desc in LINETYPES:
        doc.linetypes.add(name, pattern=[sum(abs(v) for v in pat) * k] + [v * k for v in pat], description=desc)
    for name, (col, lt, lw, desc) in LAYERS.items():
        ly = doc.layers.add(name, color=col if isinstance(col, int) else aci(col), linetype=lt, lineweight=lw)
        if not isinstance(col, int):
            ly.rgb = hx(col)
        ly.description = desc
    ds = doc.dimstyles.add("GA-DIM")
    for a, v in {"dimtxt": 2.5, "dimasz": 2.0, "dimtsz": 1.4, "dimexo": 1.0, "dimexe": 1.5, "dimgap": 0.8, "dimdli": 6.0}.items():
        ds.dxf.set(a, v * k)
    for a, v in {"dimtad": 1, "dimdec": 1, "dimzin": 8, "dimtih": 0, "dimtoh": 0, "dimtxsty": "GA-TEXT", "dimlunit": 2, "dimdsep": 46}.items():
        ds.dxf.set(a, v)
    hd["$DIMSTYLE"] = "GA-DIM"
    hd["$TEXTSTYLE"] = "GA-TEXT"
    return doc


class Canvas:
    """Model-space drawing helper with a spatial index of reserved boxes (labels and obstacles)."""

    def __init__(self, doc, k):
        self.doc, self.msp, self.k = doc, doc.modelspace(), k
        self.cell = 20.0 * k
        self.idx = defaultdict(list)
        self.overlaps = 0

    def _keys(self, b):
        c = self.cell
        for i in range(math.floor(b[0] / c), math.floor(b[2] / c) + 1):
            for j in range(math.floor(b[1] / c), math.floor(b[3] / c) + 1):
                yield i, j

    def reserve(self, b, hard=True, owner=None):
        for key in self._keys(b):
            self.idx[key].append((b, hard, owner))

    def hit(self, b, soft=True, ignore=()):
        for key in self._keys(b):
            for o, hard, owner in self.idx[key]:
                if (hard or soft) and owner not in ignore and o[0] < b[2] and b[0] < o[2] and o[1] < b[3] and b[1] < o[3]:
                    return True
        return False

    @staticmethod
    def at(layer, color=None, lw=None, lt=None, **kw):
        d = {"layer": layer}
        d.update(ca(color))
        if lw is not None:
            d["lineweight"] = lw
        if lt is not None:
            d["linetype"] = lt
        d.update(kw)
        return d

    def line(self, p, q, layer, **kw):
        return self.msp.add_line(p, q, dxfattribs=self.at(layer, **kw))

    def pline(self, pts, layer, closed=False, elevation=None, **kw):
        e = self.msp.add_lwpolyline(pts, close=closed, dxfattribs=self.at(layer, **kw))
        if elevation:
            e.dxf.elevation = elevation
        return e

    def rect(self, x0, y0, x1, y1, layer, **kw):
        return self.pline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], layer, closed=True, **kw)

    def circle(self, c, r, layer, **kw):
        return self.msp.add_circle(c, r, dxfattribs=self.at(layer, **kw))

    def arc(self, c, r, a0, a1, layer, **kw):
        return self.msp.add_arc(c, r, a0, a1, dxfattribs=self.at(layer, **kw))

    def solid(self, pts, layer, color=None):
        return self.msp.add_solid(pts, dxfattribs=self.at(layer, color=color))

    def hatch(self, loops, layer, color, pattern=None, scale=1.0, angle=0.0):
        h = self.msp.add_hatch(dxfattribs=self.at(layer))
        for pts in loops:
            h.paths.add_polyline_path(pts, is_closed=True)
        if pattern:
            h.set_pattern_fill(pattern, color=aci(color) if isinstance(color, str) else color, scale=scale, angle=angle)
            if isinstance(color, str):
                h.rgb = hx(color)
        elif isinstance(color, str):
            h.set_solid_fill(color=aci(color), rgb=hx(color))
        else:
            h.set_solid_fill(color=color)
        return h

    def fillrect(self, x0, y0, x1, y1, layer, color):
        return self.hatch([[(x0, y0), (x1, y0), (x1, y1), (x0, y1)]], layer, color)

    def text(self, s, x, y, h, layer, al="ML", style="GA-TEXT", rot=0.0, color=None, reserve=True, hard=True):
        t = self.msp.add_text(s, height=h, rotation=rot, dxfattribs=self.at(layer, color=color, style=style))
        t.set_placement((x, y), align=AL[al])
        b = tbox(s, x, y, h, al, style, rot)
        if reserve:
            self.reserve(b, hard)
        return b

    def place(self, s, cands, h, layer, style="GA-TEXT", color=None, pad=None, within=None, ignore=(), force=True, soft_first=True):
        """Put text at the first candidate (x, y, align, rot) that collides with nothing; returns the bbox or None."""
        pad = 0.2 * h if pad is None else pad
        for soft in ((True,) if soft_first == "strict" else (True, False) if soft_first else (False,)):
            for x, y, al, rot in cands:
                b = tbox(s, x, y, h, al, style, rot)
                if within and not inside(b, within):
                    continue
                if not self.hit(grow(b, pad), soft, ignore):
                    return self.text(s, x, y, h, layer, al, style, rot, color)
        if force and cands:
            self.overlaps += 1
            x, y, al, rot = cands[0]
            return self.text(s, x, y, h, layer, al, style, rot, color)
        return None

    def arrow(self, tip, d, size, layer, color=None):
        ux, uy = d
        n = math.hypot(ux, uy) or 1.0
        ux, uy = ux / n, uy / n
        bx, by = tip[0] - ux * size, tip[1] - uy * size
        px, py = -uy * size * 0.33, ux * size * 0.33
        return self.solid([tip, (bx + px, by + py), (bx - px, by - py)], layer, color)

    def cloud(self, x0, y0, x1, y1, layer, color, step):
        pts = []
        for (ax, ay), (bx, by) in [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]:
            n = max(2, round(math.hypot(bx - ax, by - ay) / step))
            for i in range(n):
                pts.append((ax + (bx - ax) * i / n, ay + (by - ay) * i / n, -0.6))
        return self.msp.add_lwpolyline(pts, format="xyb", close=True, dxfattribs=self.at(layer, color=color, lw=35))


def hatch45(cv, x0, y0, x1, y1, step, layer, color):
    """45-degree hatch as plain LINEs clipped to a rectangle (renders identically everywhere,
    unlike pattern HATCH whose preview rendering is not bit-for-bit reproducible)."""
    d = step * math.sqrt(2)                      # spacing along x for a perpendicular spacing of `step`
    c = math.floor((x0 - y1) / d) * d            # lines x - y = c, swept over the rectangle
    while c <= x1 - y0 + 1e-9:
        pa = (max(x0, c + y0), max(x0, c + y0) - c)
        pb = (min(x1, c + y1), min(x1, c + y1) - c)
        if pb[0] - pa[0] > 1e-6:
            cv.line(pa, pb, layer, color=color, lw=13)
        c += d


CPL_COL = {"belt": "#e65100", "lift": "#e65100", "power": "#d49a00", "pipe": "#1565c0", "rail": "#5d4037"}   # coupling marks by kind


def coupling_groups(cpls, gap=3.0):
    """Cluster couplings of one kind that sit on the same cut line with neighbours <= gap apart.
    Runs of 3+ become one group (one label); everything else stays single."""
    out, used = [], set()
    by_line = defaultdict(list)
    for c in cpls:
        x, y = c["_pt"]
        by_line[(c["kind"], "x", round(x, 3))].append(c)
        by_line[(c["kind"], "y", round(y, 3))].append(c)
    for key in sorted(by_line, key=lambda k_: (-len(by_line[k_]), k_)):
        axis = 1 if key[1] == "x" else 0            # same x -> run along y
        cs = sorted((c for c in by_line[key] if c["id"] not in used), key=lambda c: (c["_pt"][axis], c["id"]))
        run = []
        for c in cs + [None]:
            if c is not None and run and c["_pt"][axis] - run[-1]["_pt"][axis] <= gap:
                run.append(c)
                continue
            if len(run) >= 3:
                out.append(run)
                used.update(r["id"] for r in run)
            run = [c] if c is not None else []
    out += [[c] for c in cpls if c["id"] not in used]
    return sorted(out, key=lambda g: min(c["id"] for c in g))


def id_list(ids):
    """['C-126','C-127','C-128'] -> 'C-126…128'; non-consecutive -> 'C-120/125/129'."""
    ids = sorted(ids)
    if len(ids) == 1:
        return ids[0]
    pre = ids[0].rsplit("-", 1)[0] + "-"
    nums = [i.rsplit("-", 1)[1] for i in ids]
    if all(i.startswith(pre) for i in ids) and all(n.isdigit() for n in nums):
        v = [int(n) for n in nums]
        if v == list(range(v[0], v[0] + len(v))):
            return f"{pre}{nums[0]}…{nums[-1]}"
        return pre + "/".join(nums)
    return ", ".join(ids)


class Sheet:
    """Paper-space style placement (mm) on a model-space frame: model = origin + mm * k."""

    def __init__(self, cv, name, w, h, k, ox, oy):
        self.cv, self.name, self.w, self.h, self.k, self.ox, self.oy = cv, name, w, h, k, ox, oy

    def P(self, x, y):
        return (self.ox + x * self.k, self.oy + y * self.k)

    def box(self):
        return (self.ox, self.oy, self.ox + self.w * self.k, self.oy + self.h * self.k)

    def text(self, s, x, y, hmm, layer="A-ANNO-TEXT", al="ML", style="GA-TEXT", rot=0.0, color=None, wmax=None):
        if wmax and tw(s, hmm, style) > wmax:
            hmm = max(hmm * 0.6, hmm * wmax / tw(s, hmm, style))
        return self.cv.text(s, *self.P(x, y), hmm * self.k, layer, al, style, rot, color)

    def line(self, x0, y0, x1, y1, layer="A-ANNO-TTLB", **kw):
        return self.cv.line(self.P(x0, y0), self.P(x1, y1), layer, **kw)

    def rect(self, x0, y0, x1, y1, layer="A-ANNO-TTLB", **kw):
        return self.cv.rect(*self.P(x0, y0), *self.P(x1, y1), layer, **kw)

    def fill(self, x0, y0, x1, y1, layer, color):
        return self.cv.fillrect(*self.P(x0, y0), *self.P(x1, y1), layer, color)

    def pline(self, pts, layer, closed=False, **kw):
        return self.cv.pline([self.P(x, y) for x, y in pts], layer, closed=closed, **kw)


def frame(sh):
    """ISO-style frame: trim line, border (20 mm binding margin), field reference marks."""
    W, H = sh.w, sh.h
    sh.rect(0, 0, W, H, lw=13)
    L, B, R, T = 20, 10, W - 10, H - 10
    sh.rect(L, B, R, T, lw=70)
    nx, ny = max(4, round((R - L) / 70)), max(3, round((T - B) / 70))
    for i in range(nx + 1):
        x = L + (R - L) * i / nx
        for y0, y1 in ((B, B - 5), (T, T + 5)):
            if 0 < i < nx:
                sh.line(x, y0, x, y1, lw=18)
        if i < nx:
            xc = L + (R - L) * (i + 0.5) / nx
            sh.text(str(i + 1), xc, B - 5, 3, "A-ANNO-TTLB", "MC")
            sh.text(str(i + 1), xc, T + 5, 3, "A-ANNO-TTLB", "MC")
    letters = "ABCDEFGHJKLMNPQRSTUVWXYZ"
    for j in range(ny + 1):
        y = B + (T - B) * j / ny
        if 0 < j < ny:
            sh.line(L, y, L - 6, y, lw=18)
            sh.line(R, y, R + 5, y, lw=18)
        if j < ny:
            yc = T - (T - B) * (j + 0.5) / ny
            sh.text(letters[j], L - 6, yc, 3, "A-ANNO-TTLB", "MC")
            sh.text(letters[j], R + 5, yc, 3, "A-ANNO-TTLB", "MC")
    return L, B, R, T


def title_block(sh, x0, y0, w, info):
    """Title block (bottom of the right-hand column). Returns its top y."""
    T = "A-ANNO-TTLB"
    rows = [("REV", 9), ("FIRM", 13), ("PROJECT", 12), ("TITLE", 14), ("META1", 10), ("META2", 10)]
    hgt = sum(h for _, h in rows)
    y = y0 + hgt
    sh.rect(x0, y0, x0 + w, y, T, lw=50)

    def lab(s, x, yy):
        sh.text(s, x + 1.2, yy - 2.0, 1.8, T, "ML", "GA-TEXT", color="#6b6b6b")

    for name, h in rows:
        y1 = y - h
        sh.line(x0, y1, x0 + w, y1, T, lw=25)
        if name == "REV":
            cols = [("REV", 12), ("DATE", 26), ("DESCRIPTION", w - 12 - 26 - 30), ("BY", 30)]
            xx = x0
            vals = [info["rev"], info["date"], "Issued for review", "AI planner"]
            for (c, cw), v in zip(cols, vals):
                lab(c, xx, y)
                sh.text(v, xx + 1.5, y1 + 2.6, 2.4, T, "ML")
                xx += cw
                if xx < x0 + w - 1:
                    sh.line(xx, y, xx, y1, T, lw=18)
        elif name == "FIRM":
            sh.text("FICSIT INDUSTRIAL PLANNING", x0 + 2, y1 + 8.2, 3.6, T, "ML", "GA-BOLD")
            sh.text("AI planning pipeline  ·  composite blueprint design", x0 + 2, y1 + 3.4, 2.2, T, "ML", color="#555555")
            bw = 38
            sh.rect(x0 + w - bw - 2, y1 + 2.2, x0 + w - 2, y1 + h - 2.2, T, color="#c62828", lw=50)
            sh.text(info.get("status", "FOR REVIEW"), x0 + w - bw / 2 - 2, y1 + h / 2, 3.6, T, "MC", "GA-BOLD", color="#c62828")
        elif name == "PROJECT":
            lab("PROJECT", x0, y)
            sh.text(info["project"], x0 + 2, y1 + 3.6, 3.0, T, "ML", "GA-BOLD", wmax=w - 4)
        elif name == "TITLE":
            lab("DRAWING TITLE", x0, y)
            sh.text(info["title"], x0 + 2, y1 + 4.6, 4.0, T, "ML", "GA-BOLD", wmax=w - 4)
        else:
            cells = ([("SCALE", info["scale"]), ("DATE", info["date"]), ("DRAWN", "AI planner"), ("CHECKED", "AI reviewer")] if name == "META1"
                     else [("DRAWING No.", info["number"]), ("REV", info["rev"]), ("SHEET", info["sheet"]), ("UNITS", info.get("units", "m"))])
            widths = [w * 0.31, w * 0.23, w * 0.23, w * 0.23] if name == "META1" else [w * 0.40, w * 0.14, w * 0.23, w * 0.23]
            xx = x0
            for (c, v), cw in zip(cells, widths):
                lab(c, xx, y)
                sh.text(v, xx + 1.5, y1 + 3.0, 2.6, T, "ML", "GA-BOLD" if c in ("DRAWING No.", "REV") else "GA-TEXT", wmax=cw - 3)
                xx += cw
                if xx < x0 + w - 1:
                    sh.line(xx, y, xx, y1, T, lw=18)
        y = y1
    return y0 + hgt


def fit_text(s, h, wmax, style):
    """s, cut with an ellipsis if even at height h it is wider than wmax (table cells shrink text to 0.6 h first)."""
    if tw(s, h, style) <= wmax:
        return s
    while len(s) > 1 and tw(s + "…", h, style) > wmax:
        s = s[:-1]
    return s.rstrip(" ,·") + "…"


def table(sh, x0, ytop, cols, rows, title=None, h=2.1, rh=4.0, layer="A-ANNO-SCHD", swatch=None, row_colors=None, color_cols=(1,)):
    """Simple ruled table in paper mm. cols: [(header, width, align)]. Returns the bottom y."""
    y = ytop
    wsum = sum(c[1] for c in cols)
    if title:
        sh.text(title, x0, y - 2.6, 2.8, layer, "ML", "GA-BOLD")
        y -= 5.2
    sh.fill(x0, y - rh, x0 + wsum, y, layer, "#e9ecef")
    sh.rect(x0, y - rh * (len(rows) + 1), x0 + wsum, y, layer, lw=25)
    xx = x0
    for hdr, cw, al in cols:
        sh.text(hdr, xx + (1.0 if al == "L" else cw / 2 if al == "C" else cw - 1.0), y - rh / 2, h * 0.9, layer, "M" + al, "GA-NBOLD", wmax=cw - 1.5)
        xx += cw
    y -= rh
    sh.line(x0, y, x0 + wsum, y, layer, lw=25)
    for ri, row in enumerate(rows):
        xx = x0
        for ci, ((hdr, cw, al), v) in enumerate(zip(cols, row)):
            if swatch and ci == 0 and v:
                sh.fill(xx + 1, y - rh + 0.9, xx + cw - 1, y - 0.9, layer, v)
            else:
                col = row_colors[ri] if row_colors and row_colors[ri] and ci in color_cols else None
                v = fit_text(str(v), h * 0.6, cw - 1.5, "GA-NARROW")
                sh.text(v, xx + (1.0 if al == "L" else cw / 2 if al == "C" else cw - 1.0), y - rh / 2, h, layer, "M" + al, "GA-NARROW", color=col, wmax=cw - 1.5)
            xx += cw
        y -= rh
        sh.line(x0, y, x0 + wsum, y, layer, lw=13)
    xx = x0
    for _, cw, _ in cols[:-1]:
        xx += cw
        sh.line(xx, ytop - (5.2 if title else 0), xx, y, layer, lw=13)
    return y


def save_dxf(doc, path, summary, warnings):
    # ezdxf appends CLASS entries for the entity types in use by iterating a set (hash-seed order);
    # registering them first in sorted order makes the CLASSES section, and so the file, reproducible
    for t in sorted(doc.entitydb.dxf_types_in_use()):
        doc.classes.add_class(t)
    doc.saveas(path)
    # audit a fresh read of the saved file: auditing the live document reorders the OBJECTS section
    # non-deterministically (hash-seed dependent), and this also checks exactly what was written
    auditor = ezdxf.readfile(path).audit()
    errs = [str(e.message) for e in auditor.errors]
    counts = Counter(e.dxf.layer for e in doc.modelspace())
    name = os.path.basename(path)
    summary["dxf"][name] = {"entities": dict(sorted(counts.items())), "total": sum(counts.values()),
                            "audit": {"errors": len(errs), "fixes": len(auditor.fixes), "messages": errs[:10]}}
    if errs:
        warnings.append(f"{name}: audit reported {len(errs)} errors")
    return summary["dxf"][name]


def render(doc, box, sheet_mm, png, svg=None):
    """Render model space to PNG (and SVG) cropped to the sheet frame box (model coords)."""
    cfg = Configuration(background_policy=BackgroundPolicy.WHITE, color_policy=ColorPolicy.COLOR,
                        lineweight_policy=LineweightPolicy.ABSOLUTE, lineweight_scaling=1.0)
    ctx = RenderContext(doc)
    wmm, hmm = sheet_mm
    fig = plt.figure(figsize=(wmm / 25.4, hmm / 25.4), dpi=PX_PER_MM * 25.4)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_axis_off()
    Frontend(ctx, MatplotlibBackend(ax, adjust_figure=False), config=cfg).draw_layout(doc.modelspace(), finalize=True)
    ax.set_xlim(box[0], box[2])
    ax.set_ylim(box[1], box[3])
    ax.set_aspect("equal")
    fig.savefig(png, dpi=PX_PER_MM * 25.4, facecolor="white")
    plt.close(fig)
    if svg:
        be = esvg.SVGBackend()
        Frontend(RenderContext(doc), be, config=cfg).draw_layout(doc.modelspace(), finalize=True)
        page = elayout.Page(wmm, hmm, elayout.Units.mm, margins=elayout.Margins.all(0))
        with open(svg, "w") as fh:
            fh.write(be.get_string(page, settings=elayout.Settings(fit_page=True)))


# ======================================================================== layout model helpers
NO_STAIR = {"x0": 0.0, "x1": 0.0, "y0": 0.0, "y1": 0.0, "flights": [], "landings": [], "none": True}


def normalize(lay):
    """Fill optional parts of the layout schema with empty defaults, so production plants (layout.py) and base facilities
    (facility.py: power, storage, outpost) go through the same drawing code. Mutates and returns lay."""
    for k, v in (("streams", []), ("flows", []), ("steps", []), ("raw", []), ("tiles", []), ("couplings", []), ("issues", []), ("stats", {}),
                 ("facility", {}), ("site", {})):
        if lay.get(k) is None:
            lay[k] = v
    if not lay.get("stair"):
        lay["stair"] = dict(NO_STAIR)
    lay["meta"] = lay.get("meta") or {}
    b = lay.setdefault("building", {})
    floors = lay.get("floors") or []
    b.setdefault("length", max([m["x"] + m["w"] / 2 for f in floors for m in f.get("machines", [])] + [8.0]))
    b.setdefault("width", max([m["y"] + m["l"] / 2 for f in floors for m in f.get("machines", [])] + [8.0]))
    b.setdefault("core", [0, 0])
    b.setdefault("header", [b["core"][1], b["core"][1]])
    b.setdefault("rows", [b["header"][1], b["length"]])
    for fi, f in enumerate(floors):
        f.setdefault("id", f"L{fi + 1}")
        f.setdefault("index", fi)
        f.setdefault("name", f["id"])
        f.setdefault("ffl", 0.0 if fi == 0 else floors[fi - 1]["ffl"] + floors[fi - 1].get("height", 12))
        f.setdefault("height", 12)
        for k in ("walls", "columns", "machines", "nodes", "belts", "lifts", "risers", "openings", "signs", "zones", "rows", "steps", "pipes",
                  "fluidNodes", "rails"):
            if f.get(k) is None:
                f[k] = []
        pw = f.get("power") or {}
        pw.setdefault("poles", [])
        pw.setdefault("lines", [])
        f["power"] = pw
        f.setdefault("walk", {})
        f.setdefault("zBus", 0.0)
        f.setdefault("powerMW", sum(m.get("powerMW", 0) or 0 for m in f["machines"]))
        for m in f["machines"]:
            if m.get("item") is None:
                m["item"] = ""
            m.setdefault("powerMW", 0.0)
            m.setdefault("clock", 1.0)
            m.setdefault("h", 4.0)
            m.setdefault("yaw", 0)
            m.setdefault("in", [])
            m.setdefault("out", [])
            if m["powerMW"] is None:
                m["powerMW"] = 0.0
    b["height"] = b.get("height") or (floors[-1]["ffl"] + floors[-1]["height"] if floors else 12)
    # facility belts and pipes may carry only an item: give each item one stream so colours and keys work
    by_item = {s_.get("item"): s_["id"] for s_ in lay["streams"]}
    known = {s_["id"] for s_ in lay["streams"]}
    for f in floors:
        for b_ in f["belts"] + f["pipes"]:
            if b_.get("stream") in known:
                continue
            if b_.get("stream"):            # facility lane ids (not in layout.streams): colour by item instead
                b_["laneStream"] = b_.pop("stream")
            it = b_.get("item") or b_.get("fluid") or "?"
            if it not in by_item:
                sid = f"S-{len(by_item) + 1:02d}"
                while any(s_["id"] == sid for s_ in lay["streams"]):
                    sid += "X"
                by_item[it] = sid
                lay["streams"].append({"id": sid, "item": it, "kind": "fluid" if "fluid" in b_ else "internal", "rate": b_.get("rate", 0),
                                       "tier": b_.get("tier", ""), "auto": True})
            b_["stream"] = by_item[it]
            b_.setdefault("item", it)
    for s_ in lay["streams"]:
        s_.setdefault("segments", [])
        if "span" not in s_:
            on = [fi for fi, f in enumerate(floors) if any(b_.get("stream") == s_["id"] for b_ in f["belts"] + f["pipes"])] or [0]
            s_["span"] = [min(on), max(on)]
    return lay


class Ctx:
    def __init__(self, lay, src, date):
        normalize(lay)
        self.lay, self.src, self.date = lay, src, date
        self.has_stair = not lay["stair"].get("none")
        fac = lay["meta"].get("facility") or {}
        self.fkind = fac.get("kind", "production")
        self.fid = fac.get("id") or fac.get("site") or ""
        self.streams = {s["id"]: s for s in lay["streams"]}
        self.stub_streams = []
        # flows may name a stream the layout did not route (e.g. a partial layout): give it a stub entry
        for fl in lay.get("flows", []):
            sid = fl.get("stream")
            if sid and sid not in self.streams:
                self.streams[sid] = {"id": sid, "item": fl["item"], "kind": "internal", "rate": fl["rate"], "tier": tier_of(fl["rate"]),
                                     "span": [0, 0], "segments": [], "perFloor": {}, "stub": True}
                self.stub_streams.append(sid)
        self.scol = {sid: STREAM_PAL[i % len(STREAM_PAL)] for i, sid in enumerate(self.streams)}
        self.by_item = {s["item"]: s for s in lay["streams"]}
        self.steps = {s["item"]: s for s in lay["steps"]}
        self.code = project_code(lay)
        B = lay["building"]
        self.L, self.W = B["length"], B["width"]
        ts = lay.get("stats", {}).get("tiles", {})
        self.S = ts.get("sizeM") or 48.0
        self.designer = ts.get("designer", "mk3")         # None before the Blueprint Designer is unlocked (tier < 4): build by hand
        self.tier = fac.get("tier")
        self.designer_note = None
        if self.designer and isinstance(self.tier, int) and self.tier < 4:
            self.designer_note = (f"layout tiles say the {self.designer} designer, but tier {self.tier} has no Blueprint Designer "
                                  "(unlocked at tier 4): the sheets say so; build by hand")
            self.designer = None
        if self.designer:
            self.tile_word, self.tile_desc = "tiles", f"{self.designer}, {self.S:.0f} m"
        else:
            self.tile_word = "sections"
            self.tile_desc = f"{self.S:.0f} m, no blueprint designer" + (f" at tier {self.tier}" if self.tier is not None else "") + ": build by hand"
        self.nF = len(lay["floors"])
        self.has_pfd = bool(lay["steps"] or lay["flows"])          # facilities (power, storage, outpost) have no process flow
        self.n_sheets = self.nF + 1 + self.has_pfd
        mnames = sorted({s["machine"] for s in lay["steps"]})
        self.mcol = {m: MACHINE_COL.get(m, STREAM_PAL[(i * 5 + 3) % len(STREAM_PAL)]) for i, m in enumerate(mnames)}
        for f in lay["floors"]:
            for m in f["machines"]:
                if m["machine"] not in self.mcol:
                    role = m.get("role", "process")
                    self.mcol[m["machine"]] = MACHINE_COL.get(m["machine"]) or ("#78909c" if "Miner" in m["machine"] else ROLE_COL.get(role, "#888888"))
        self.fac = lay["facility"] or {}
        self.ports = self.fac.get("ports") or []
        for p_ in self.ports:
            if not p_.get("item"):
                p_["item"] = "Power" if p_.get("mode") == "power" else ""
        hp_list = {hp.get("tag"): hp for hp in self.fac.get("handPlaced") or []}
        self.hand = {}                     # tag -> reason, for machines drawn dashed with PLACE BY HAND
        for f in lay["floors"]:
            for m in f["machines"]:
                if m.get("handPlaced") or m["tag"] in hp_list:
                    m["handPlaced"] = True
                    self.hand[m["tag"]] = (m.get("reason") or hp_list.get(m["tag"], {}).get("reason")
                                           or ("miners cannot be in blueprints" if "Miner" in m["machine"] else "not allowed in blueprints"))
        self.hand_extra = [hp for t, hp in sorted(hp_list.items(), key=lambda kv: str(kv[0])) if t not in self.hand]   # e.g. on no floor
        self.world = (lay["meta"].get("facility") or {}).get("world")
        self.gwarn = []                    # facility gate warnings (gates.json next to the layout): (tag or None, x, y, text)
        gp = os.path.join(os.path.dirname(os.path.abspath(src)), "gates.json") if src else ""
        if self.fkind != "production" and gp and os.path.exists(gp):
            try:
                gates_ = json.load(open(gp))
            except (OSError, ValueError):
                gates_ = {}
            n_ = 0
            for gname, gv in sorted(gates_.items()):
                for w in (gv.get("warnings") or []) if isinstance(gv, dict) else []:
                    mm = re.search(r"at \((-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)\)", str(w))
                    if mm:
                        n_ += 1
                    self.gwarn.append((f"W{n_}" if mm else None, float(mm.group(1)) if mm else None, float(mm.group(2)) if mm else None,
                                       f"{gname.split()[0]}: {w}"))
        sx0 = min(lay["stair"]["x0"], 0.0)
        ext = [sx0, 0.0, self.L, self.W]
        # facilities: machines, pipes and belts may stand outside the slab (open water, terrain); plants: their hand-placed items
        # (a miner on its node, an extractor in the water) and the hand-routed runs to them
        for f in lay["floors"]:
            for m in f["machines"]:
                if self.fkind == "production" and not m.get("handPlaced"):
                    continue
                hw, hl = (m["l"] / 2, m["w"] / 2) if m.get("yaw", 0) % 180 else (m["w"] / 2, m["l"] / 2)
                ext = [min(ext[0], m["x"] - hw - 1), min(ext[1], m["y"] - hl - 1), max(ext[2], m["x"] + hw + 1), max(ext[3], m["y"] + hl + 1)]
            for b in f["belts"] + f["pipes"]:
                if self.fkind == "production" and not b.get("handRouted"):
                    continue
                for q in b["points"]:
                    ext = [min(ext[0], q[0] - 1), min(ext[1], q[1] - 1), max(ext[2], q[0] + 1), max(ext[3], q[1] + 1)]
        self.ext = tuple(ext)
        self.features = {}                 # what the drawings show (cad-summary.json features), filled while drawing
        self.cpl = coupling_geo(self)
        self.tile_cpl = Counter(t for c in self.cpl for t in c["tiles"])
        fidx = {f["id"]: i for i, f in enumerate(lay["floors"])}
        self.lift_cpl = {(c["stream"], fidx.get(c["floor"])): c["id"] for c in self.cpl if c["kind"] == "lift"}
        self.modules = module_library(lay)
        self.row_mod = {r: m for m in self.modules for r in m["rows"]}
        site = lay.get("site") or {}
        self.cells = max(1, int(site.get("cells", 1) or 1))
        self.cell_pitch = float(site.get("pitchM") or (self.L + 16.0))
        self.cell_offsets = site.get("offsetsM") or [[k * self.cell_pitch, 0.0, 0.0] for k in range(self.cells)]
        self.archetype = B.get("archetype", "hall")
        self.has_trunk = any(b["kind"] == "trunk" for f in lay["floors"] for b in f["belts"])

    def kind_title(self, name):
        """Sheet title part: the floor name for plants, 'POWER PLANT PP-1' / 'STORAGE HUB HUB' / 'OUTPOST OP-Fe1' for facilities."""
        if self.fkind == "production":
            return name.upper()
        t = KIND_TITLE.get(self.fkind, self.fkind.upper())
        return f"{t} {self.fid}".strip() if self.fid and self.fid.upper() not in t.split() else t

    def tile_id(self, fid, x, y):
        nx, ny = math.ceil(self.L / self.S - 1e-9), math.ceil(self.W / self.S - 1e-9)
        i, j = min(nx - 1, max(0, int(x // self.S))), min(ny - 1, max(0, int(y // self.S)))
        return f"{fid}-{chr(65 + j)}{i + 1}"

    def info(self, title, number, sheet_no, scale, units="m"):
        m = self.lay["meta"]
        proj = m.get("project", "")
        if m.get("title"):
            proj += " — " + m["title"]
        return {"project": proj, "title": title, "number": number, "rev": m.get("rev", "A"), "date": self.date,
                "scale": scale, "sheet": f"{sheet_no} of {self.n_sheets}", "status": "FOR REVIEW", "units": units}


MACH_LETTER = {"Smelter": "S", "Foundry": "F", "Constructor": "C", "Assembler": "A", "Manufacturer": "M", "Refinery": "R", "Blender": "B",
               "Packager": "P", "Particle Accelerator": "X", "Quantum Encoder": "Q", "Converter": "V"}


def module_library(lay):
    """Row-module catalogue (layout.stats.modules) with short codes: '5xConstructor[1in]' -> MOD-C5,
    '2xSmelter[1in] + 3xFoundry[2in]' -> MOD-S2F3. Same code for different signatures gets a suffix (MOD-M1b)."""
    lib = ((lay.get("stats") or {}).get("modules") or {}).get("library") or []
    out, seen = [], Counter()
    for m in lib:
        segs = []
        for part in str(m.get("module", "")).split(" + "):
            mm = re.match(r"\s*(\d+)\s*x\s*(.+?)\s*(?:\[(\d+)in\])?\s*$", part)
            if mm:
                segs.append((int(mm.group(1)), mm.group(2)))
        if not segs:
            continue
        code = "MOD-" + "".join(f"{MACH_LETTER.get(mach, mach[:1].upper())}{n}" for n, mach in segs)
        seen[code] += 1
        if seen[code] > 1:
            code += chr(96 + seen[code])
        out.append({"code": code, "label": " + ".join(f"{n}x{mach}" for n, mach in segs), "sig": m["module"],
                    "uses": int(m.get("uses", len(m.get("rows", [])))), "rows": list(m.get("rows", []))})
    return out


def rows_compact(rows):
    """['L1-R8','L1-R9','L2-R1','L2-R2','L2-R3','L2-R7'] -> 'L1 R8-9 · L2 R1-3,7'."""
    by = defaultdict(list)
    for r in rows:
        mm = re.match(r"(.+)-R(\d+)$", r)
        if mm:
            by[mm.group(1)].append(int(mm.group(2)))
    parts = []
    for fid in sorted(by):
        v = sorted(by[fid])
        runs, a = [], v[0]
        for x, y in zip(v, v[1:] + [None]):
            if y != x + 1:
                runs.append(f"{a}-{x}" if x > a else f"{a}")
                a = y
        parts.append(f"{fid} R" + ",".join(runs))
    return " · ".join(parts)


def coupling_geo(ctx):
    """Plan position and the two tiles of every coupling."""
    lay, S = ctx.lay, ctx.S
    out = []
    floors = {f["id"]: f for f in lay["floors"]}
    for c in lay.get("couplings", []):
        fid = c.get("floor")
        if c["kind"] in ("belt", "pipe", "rail"):   # a belt, pipe or rail cut at a tile edge: the bridge piece is built by hand
            x, y = c["at"][0], c["at"][1]
            xcut = abs(x / S - round(x / S)) < 1e-6 and 0 < x < ctx.L
            tiles = list(c["tiles"]) if c.get("tiles") else ([ctx.tile_id(fid, x - 0.1, y), ctx.tile_id(fid, x + 0.1, y)] if xcut
                                                             else [ctx.tile_id(fid, x, y - 0.1), ctx.tile_id(fid, x, y + 0.1)])
            out.append({"id": c["id"], "kind": c["kind"], "floor": fid, "x": x, "y": y, "tiles": tiles, "stream": c.get("stream"), "axis": "x" if xcut else "y",
                        "item": c.get("item"), "tier": c.get("tier")})
        elif c["kind"] == "lift":
            out.append({"id": c["id"], "kind": "lift", "floor": fid, "x": c["at"][0], "y": c["at"][1], "tiles": list(c.get("tiles", [])), "stream": c.get("stream"), "axis": "z"})
        elif c["kind"] == "power":
            f = floors.get(fid)
            if not f:
                continue
            pos = {p["id"]: (p["x"], p["y"]) for p in f["power"]["poles"]}
            pos.update({m["tag"]: (m["x"], m["y"]) for m in f["machines"]})
            a, b = pos.get(c["from"]), pos.get(c["to"])
            if not a or not b:
                continue
            x, y, axis = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, "x"
            for ax_ in (0, 1):
                lo, hi = sorted((a[ax_], b[ax_]))
                cuts = [S * kk for kk in range(int(lo // S) + 1, int(hi // S) + 1) if lo < S * kk < hi]
                if cuts and abs(b[ax_] - a[ax_]) > 1e-9:
                    t = (cuts[0] - a[ax_]) / (b[ax_] - a[ax_])
                    x, y, axis = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, "xy"[ax_]
                    break
            out.append({"id": c["id"], "kind": "power", "floor": fid, "x": x, "y": y, "tiles": list(c.get("tiles", [])), "stream": None, "axis": axis})
    return out


def walk_pockets(f, L, W):
    """Re-run the layout.py walk grid to find free floor that is not reachable from the stair door."""
    nx, ny = int(L / CELL), int(W / CELL)
    blocked = bytearray(nx * ny)

    def rect(x0, y0, x1, y1):
        i0, i1 = max(0, int((x0 - PLAYER_R) / CELL)), min(nx - 1, int((x1 + PLAYER_R) / CELL))
        j0, j1 = max(0, int((y0 - PLAYER_R) / CELL)), min(ny - 1, int((y1 + PLAYER_R) / CELL))
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                blocked[i * ny + j] = 1

    for m in f["machines"]:
        rect(m["x"] - m["w"] / 2, m["y"] - m["l"] / 2, m["x"] + m["w"] / 2, m["y"] + m["l"] / 2)
    for o in f["lifts"] + f["risers"] + [o for o in f["openings"] if o.get("slab")]:
        rect(o["x"] - LIFT / 2, o["y"] - LIFT / 2, o["x"] + LIFT / 2, o["y"] + LIFT / 2)
    for p in f["power"]["poles"]:
        rect(p["x"] - POLE / 2, p["y"] - POLE / 2, p["x"] + POLE / 2, p["y"] + POLE / 2)
    if "door" not in f:
        return []
    si, sj = int(0.5 / CELL) + 1, int(f["door"]["y"] / CELL)
    seen = set()
    if not blocked[si * ny + sj]:
        dq = deque([(si, sj)])
        seen.add((si, sj))
        while dq:
            i, j = dq.popleft()
            for a, b in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if 0 < a < nx - 1 and 0 < b < ny - 1 and not blocked[a * ny + b] and (a, b) not in seen:
                    seen.add((a, b))
                    dq.append((a, b))
    free = {(i, j) for i in range(1, nx - 1) for j in range(1, ny - 1) if not blocked[i * ny + j] and (i, j) not in seen}
    comps = []
    while free:
        start = min(free)
        comp, dq = {start}, deque([start])
        free.discard(start)
        while dq:
            i, j = dq.popleft()
            for a in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if a in free:
                    free.discard(a)
                    comp.add(a)
                    dq.append(a)
        if len(comp) * CELL * CELL >= 4.0:          # smaller slivers between racks / machines are not usable floor
            rects = []
            for i in sorted({c[0] for c in comp}):
                js = sorted(j for ii, j in comp if ii == i)
                run = [js[0], js[0]]
                for j in js[1:] + [None]:
                    if j is not None and j == run[1] + 1:
                        run[1] = j
                    else:
                        rects.append((i * CELL, run[0] * CELL, (i + 1) * CELL, (run[1] + 1) * CELL))
                        if j is not None:
                            run = [j, j]
            comps.append({"cells": len(comp), "area": len(comp) * CELL * CELL, "rects": rects})
    return comps


# ======================================================================== blocks
def machine_block(doc, m, ctx, k):
    """One block per machine kind and size (and port pattern): body, tag strip, the belt ports (green in, red out) and the pipe
    ports (blue rings, a dot for out) on the side of the body where they are. buildings.json machines (refinery: inputs on its
    +y side, so yaw 180 puts them south) and the layout's own ports (inputs south at yaw 0) both come out right."""
    hand = bool(m.get("handPlaced"))
    w, l = m["w"], m["l"]
    yaw = math.radians(m.get("yaw", 0))
    c, s = math.cos(-yaw), math.sin(-yaw)

    def loc(p):
        dx, dy = p["x"] - m["x"], p["y"] - m["y"]
        return dx * c - dy * s, dx * s + dy * c

    ports = [(kind, *loc(p)) for kind in ("in", "out", "pipeIn", "pipeOut") for p in m.get(kind, []) or []]
    default = all((kd == "in" and dy <= 0) or (kd == "out" and dy >= 0) for kd, _, dy in ports)
    sig = "" if default else "-P" + format(zlib.crc32(repr(sorted((kd, round(dx, 1), dy > 0) for kd, dx, dy in ports)).encode()) & 0xFFFFFF, "06X")
    name = "EQ-" + m["machine"].upper().replace(" ", "_").replace(".", "") + (f"-{w:g}x{l:g}") + sig + ("-HAND" if hand else "")
    if name in doc.blocks:
        return name
    blk = doc.blocks.new(name)
    col = ctx.mcol.get(m["machine"], "#888888")

    body = [(-w / 2, -l / 2), (w / 2, -l / 2), (w / 2, l / 2), (-w / 2, l / 2)]
    h = blk.add_hatch(dxfattribs={"layer": "0"})
    h.paths.add_polyline_path(body, is_closed=True)
    h.set_solid_fill(color=aci(col), rgb=hx(tint(col, 0.9 if hand else 0.74)))
    strip = [(-w / 2, -l / 2), (w / 2, -l / 2), (w / 2, -l / 2 + 0.7), (-w / 2, -l / 2 + 0.7)]
    h = blk.add_hatch(dxfattribs={"layer": "0"})
    h.paths.add_polyline_path(strip, is_closed=True)
    h.set_solid_fill(color=aci(col), rgb=hx(tint(col, 0.35)))
    blk.add_lwpolyline(body, close=True, dxfattribs={"layer": "0", "lineweight": 35, **({**ca("#c62828"), "linetype": "DASHED"} if hand else {"color": 7})})
    blk.add_line((-w / 2 + 0.35, l / 2 - 0.35), (w / 2 - 0.35, l / 2 - 0.35), dxfattribs={"layer": "0", "color": 7, "lineweight": 13})
    for kd, dx, dy in ports:   # on the edge nearest the port; e = that edge, g = inward
        e = -l / 2 if dy <= 0 else l / 2
        g = 1.0 if e < 0 else -1.0
        if kd == "in":
            blk.add_solid([(dx - 0.6, e + g * 0.05), (dx + 0.6, e + g * 0.05), (dx, e + g * 1.15)], dxfattribs={"layer": "0", **ca("#2e7d32")})
        elif kd == "out":
            blk.add_solid([(dx - 0.6, e + g * 1.2), (dx + 0.6, e + g * 1.2), (dx, e + g * 0.1)], dxfattribs={"layer": "0", **ca("#c62828")})
        else:   # pipe port: a blue ring at the edge, filled centre for an output
            blk.add_circle((dx, e + g * 0.75), 0.6, dxfattribs={"layer": "0", "lineweight": 35, **ca("#1565c0")})
            if kd == "pipeOut":
                blk.add_circle((dx, e + g * 0.75), 0.25, dxfattribs={"layer": "0", "lineweight": 50, **ca("#1565c0")})
    htag = min(3.0 * k, 0.86 * w / tw("XX-000", 1, "GA-NBOLD"), 0.22 * l)
    hsm = min(1.5 * k, 0.12 * l)
    for tag, y, hh, st, al, x in (("TAG", l * 0.17, htag, "GA-NBOLD", "MC", 0.0), ("ITEM", -l * 0.07, min(2.0 * k, 0.15 * l), "GA-NARROW", "MC", 0.0),
                                  ("CLOCK", -l / 2 + 0.7 + 0.9 * hsm, hsm, "GA-NARROW", "ML", -w / 2 + 0.4),
                                  ("POWER", -l / 2 + 0.7 + 0.9 * hsm, hsm, "GA-NARROW", "MR", w / 2 - 0.4),
                                  ("RECIPE", -l * 0.25, hsm, "GA-NARROW", "MC", 0.0)):
        ad = blk.add_attdef(tag, (x, y), dxfattribs={"height": hh, "style": st, "layer": "0", "color": 7})
        ad.set_placement((x, y), align=AL[al])
        ad.dxf.prompt = tag.title()
        if tag == "RECIPE":
            ad.is_invisible = True
    if hand:   # hand-placed: fixed PLACE BY HAND tag above the TAG, the reason (HAND attribute) under the ITEM
        hpb = min(1.8 * k, 0.86 * w / tw("PLACE BY HAND", 1, "GA-NBOLD"), 0.1 * l)
        ad = blk.add_attdef("HANDTAG", (0, 0), "PLACE BY HAND", dxfattribs={"height": hpb, "style": "GA-NBOLD", "layer": "0", **ca("#c62828")})
        ad.set_placement((0, l * 0.17 + htag * 0.75 + hpb * 0.9), align=AL["MC"])
        ad.dxf.prompt = "Hand-placed"
        ad = blk.add_attdef("HAND", (0, -l * 0.17), dxfattribs={"height": hsm, "style": "GA-NARROW", "layer": "0", **ca("#c62828")})
        ad.set_placement((0, -l * 0.17), align=AL["MC"])
        ad.dxf.prompt = "Why by hand"
    return name


def gen_mw(ctx, m):
    """Electrical output of one generator: its own producedMW, else a share of facility.power.producedMW."""
    if m.get("producedMW") is not None:
        return float(m["producedMW"])
    if (m.get("powerMW") or 0) < 0:
        return -float(m["powerMW"])
    gens = [g for f in ctx.lay["floors"] for g in f["machines"] if g.get("role") == "generator"]
    return float((ctx.fac.get("power") or {}).get("producedMW") or 0) / max(1, len(gens))


def machine_attribs(ctx, m):
    """ATTRIB values for a machine block; facility roles show fuel and output, stored item, or dock mode instead of recipe and clock."""
    role = m.get("role", "process")
    v = {"TAG": m["tag"], "ITEM": m["item"], "CLOCK": pct(m.get("clock", 1)), "POWER": f"{fmt(m.get('powerMW', 0))} MW",
         "RECIPE": ctx.steps.get(m["item"], {}).get("recipe", m.get("recipe", ""))}
    if role == "generator":
        v["ITEM"] = m.get("fuel") or m["item"] or "generator"
        v["POWER"] = f"+{fmt(gen_mw(ctx, m))} MW"
    elif role == "storage":
        v["ITEM"] = m["item"] or "(any)"
        v["CLOCK"] = f"{m['slots']} slots" if m.get("slots") else ""
        v["POWER"] = ""
    elif role in ("station", "platform"):
        d = m.get("dock") or {}
        v["ITEM"] = (f"{d.get('mode', role).upper()} {'LOAD' if d.get('load') else 'UNLOAD'}" + (f" · {m['item']}" if m["item"] else "")) if d else role.upper()
        v["CLOCK"] = f"dock {d['side']}" if d.get("side") else ""
    elif role == "extractor":
        v["ITEM"] = m["item"] or m.get("fuel") or ("Water" if "Water" in m["machine"] else "")
    if m.get("handPlaced"):
        v["HAND"] = ctx.hand.get(m["tag"], "")
        v["HANDTAG"] = "PLACE BY HAND"
    return v


FLIP_AL = {"L": "R", "R": "L", "C": "C", "B": "T", "T": "B", "M": "M"}


def upright(a):
    """Keep TEXT / ATTRIB readable from the south or east: a rotation in (90, 270] degrees is turned by 180 about its anchor."""
    r = a.dxf.rotation % 360
    if 90 + 1e-6 < r <= 270 + 1e-6:
        al, p1, p2 = a.get_placement()
        anchor = p1 if al == TA.LEFT or p2 is None else p2
        key = next((k_ for k_, v_ in AL.items() if v_ == al), "ML")
        a.dxf.rotation = (r - 180) % 360
        a.set_placement(anchor, align=AL[FLIP_AL[key[0]] + FLIP_AL[key[1]]])


def simple_blocks(doc):
    if "LIFT-DROP" in doc.blocks:
        return
    a = {"layer": "0", "color": 0}
    for name in ("LIFT-DROP", "LIFT-RISE"):
        b = doc.blocks.new(name)
        r = LIFT / 2
        b.add_lwpolyline([(-r, -r), (r, -r), (r, r), (-r, r)], close=True, dxfattribs={**a, "lineweight": 25})
        b.add_line((-r, -r), (r, r), dxfattribs=a)
        b.add_line((-r, r), (r, -r), dxfattribs=a)
        if name == "LIFT-RISE":
            b.add_circle((0, 0), r * 0.55, dxfattribs=a)
    r = NODE / 2
    b = doc.blocks.new("NODE-SPLIT")
    b.add_lwpolyline([(-r, -r), (r, -r), (r, r), (-r, r)], close=True, dxfattribs={**a, "lineweight": 25})
    b.add_solid([(-r * 0.7, -r * 0.6), (r * 0.7, -r * 0.6), (0, r * 0.7)], dxfattribs=a)
    b = doc.blocks.new("NODE-MERGE")
    b.add_lwpolyline([(-r, -r), (r, -r), (r, r), (-r, r)], close=True, dxfattribs={**a, "lineweight": 25})
    b.add_solid([(-r * 0.7, r * 0.6), (r * 0.7, r * 0.6), (0, -r * 0.7)], dxfattribs=a)
    b = doc.blocks.new("RISER")
    r = LIFT / 2
    b.add_lwpolyline([(-r, -r), (r, -r), (r, r), (-r, r)], close=True, dxfattribs={**a, "lineweight": 35})
    b.add_line((-r, -r), (r, r), dxfattribs=a)
    b.add_line((-r, r), (r, -r), dxfattribs=a)
    b.add_circle((0, 0), r * 0.7, dxfattribs={**a, "lineweight": 25})
    b = doc.blocks.new("POWER-POLE")
    hh = b.add_hatch(dxfattribs=a)
    hh.paths.add_polyline_path([(POLE_R * math.cos(t / 8 * math.tau), POLE_R * math.sin(t / 8 * math.tau)) for t in range(8)], is_closed=True)
    hh.set_solid_fill(color=0)
    b.add_circle((0, 0), POLE_R, dxfattribs=a)
    b = doc.blocks.new("POWER-RISER")
    r = 0.6
    b.add_lwpolyline([(-r, -r), (r, -r), (r, r), (-r, r)], close=True, dxfattribs={**a, "lineweight": 35})
    b.add_line((-r, -r), (r, r), dxfattribs=a)
    b.add_line((-r, r), (r, -r), dxfattribs=a)
    b = doc.blocks.new("COUPLING")
    r = 0.9
    hh = b.add_hatch(dxfattribs=a)
    hh.paths.add_polyline_path([(0, -r), (r, 0), (0, r), (-r, 0)], is_closed=True)
    hh.set_solid_fill(color=0)
    b.add_lwpolyline([(0, -r), (r, 0), (0, r), (-r, 0)], close=True, dxfattribs={**a, "color": 7, "lineweight": 18})


# ======================================================================== GA plan
def row_callouts(ctx, f):
    out = []
    for ri, r in enumerate(f["rows"]):
        mod = ctx.row_mod.get(f"{f['id']}-R{ri + 1}")
        lines = [(f"ROW {ri + 1}" + (f"  ·  {mod['code']} ({mod['label']})" if mod else ""), 2.6, "GA-BOLD")]
        for sg in r["segs"]:
            s = ctx.steps.get(sg["item"], {})
            tags = sg.get("tags") or []
            tr = f"{tags[0]}..{tags[-1][-3:]}" if len(tags) > 1 else (tags[0] if tags else "")
            mw = sum(m["powerMW"] for m in f["machines"] if m["tag"] in tags)
            lines.append((sg["item"], 2.3, "GA-TEXT"))
            lines.append((f"{sg['n']}× {s.get('machine', '?')} @ {pct(s.get('clock', 1))}  ·  {tr}  ·  {fmt(mw)} MW", 2.0, "GA-NARROW"))
        out.append({"row": ri + 1, "yc": (r["yfIn"] + r["yfOut"]) / 2, "y0": r["y0"], "y1": r["y1"],
                    "x_end": max(sg["x1"] for sg in r["segs"]), "lines": lines})
    return out


def stream_route(s, fi, lift_cpl=None):
    """Route of a stream through floor fi; lift_cpl maps (stream, upper floor index) to the riser coupling id."""
    route = []
    cp = lift_cpl or {}
    for g in s["segments"]:
        c = cp.get((s["id"], max(g["from"], g["to"])))
        tag = f" [{c}]" if c else ""
        if g["to"] == fi:
            route.append(f"from L{g['from'] + 1}{tag}")
        if g["from"] == fi:
            route.append(f"{g['dir']} to L{g['to'] + 1}{tag}")
    if s["kind"] == "raw" and fi == 0:
        route.insert(0, "INTAKE")
    if s["kind"] == "product" and fi == 0:
        route.append("DISPATCH")
    return route


def route_short(s, fi):
    """Compact riser route for the bus key, e.g. '▲ from L1 to L3', 'INTAKE', '▼ from L2 · DISPATCH'."""
    arr = [g for g in s["segments"] if g["to"] == fi]
    dep = [g for g in s["segments"] if g["from"] == fi]
    parts = []
    if arr or dep:
        d = (arr or dep)[0]["dir"]
        parts.append(("▲ " if d == "up" else "▼ ") + " ".join([f"from L{g['from'] + 1}" for g in arr] + [f"to L{g['to'] + 1}" for g in dep]))
    if s["kind"] == "raw" and fi == 0:
        parts.insert(0, "INTAKE")
    if s["kind"] == "product" and fi == 0:
        parts.append("DISPATCH")
    return " · ".join(parts)


def bus_keys(ctx, fi):
    out = []
    for s in ctx.lay["streams"]:
        if s["span"][0] <= fi <= s["span"][1] and "x" in s:
            r = route_short(s, fi)
            out.append((s["x"], f"{s['id']}  {s['item']} · {fmt(s['rate'])}/min {s['tier']}" + (f" · {r}" if r else ""), s["id"]))
    return out


KEY_H = 2.2


def ga_margins(ctx, fi):
    f = ctx.lay["floors"][fi]
    callouts = row_callouts(ctx, f)
    keys = bus_keys(ctx, fi)
    east = 7 + max([max(tw(t, h, s) for t, h, s in c["lines"]) for c in callouts] + [20]) + 3
    south = 3 + max([tw(t, KEY_H, "GA-NARROW") for _, t, _ in keys] + [10]) + 8
    return callouts, keys, 30.0, east, south, 33.0


def ga_scale(ctx):
    """One sheet size and scale for the whole GA set (the most demanding floor decides)."""
    sx0 = min(ctx.lay["stair"]["x0"], 0.0)
    marg = [ga_margins(ctx, fi)[2:] for fi in range(ctx.nF)]
    west, east, south, north = (max(m[i] for m in marg) for i in range(4))
    for sname, swd, sht in SHEETS:
        rw, rh = (swd - 10 - PANEL_W - 4) - (20 + 4), sht - 20 - 8
        aw, ah = rw - west - east, rh - south - north
        if aw < 20 or ah < 20:
            continue
        ex0, ey0, ex1, ey1 = ctx.ext
        kmin = max((ex1 - ex0) / aw, (ey1 - ey0) / ah)
        scale = next(s for s in SCALES if s / 1000 >= kmin - 1e-9) if kmin <= SCALES[-1] / 1000 else SCALES[-1]
        if scale <= (1000 if ctx.fkind == "production" else 500):   # facilities: large equipment, few floors -> go up a sheet size for 1:500
            break
    return sname, swd, sht, scale


def ga_sheet(ctx, fi, outdir, summary, warnings):
    lay = ctx.lay
    f = lay["floors"][fi]
    L, W, st = ctx.L, ctx.W, lay["stair"]
    fid = f["id"]
    sx0 = min(st["x0"], 0.0)
    callouts, keys, west, east, south, north = ga_margins(ctx, fi)
    sname, swd, sht, scale = ctx.ga_sheet
    if scale > 1000:
        warnings.append(f"ga-{fid}: building needs 1:{scale} on {sname}; text in machines will be small")
    k = scale / 1000
    doc = new_doc(k)
    cv = Canvas(doc, k)
    simple_blocks(doc)
    px0, px1, py0, py1 = 24, swd - 10 - PANEL_W - 4, 14, sht - 14
    ex0, ey0, ex1, ey1 = ctx.ext        # building, plus facility items outside the slab (extractors on open water, approach track ...)
    bx0, bx1, by0, by1 = ex0 - west * k, ex1 + east * k, ey0 - south * k, ey1 + north * k
    ox = round(((bx0 + bx1) / 2 - (px0 + px1) / 2 * k) / k) * k
    oy = round(((by0 + by1) / 2 - (py0 + py1) / 2 * k) / k) * k
    sh = Sheet(cv, sname, swd, sht, k, ox, oy)
    Lb, Bb, Rb, Tb = frame(sh)
    cv.reserve((*sh.P(Rb - PANEL_W, Bb), *sh.P(Rb, Tb)))
    M = lambda mm: mm * k  # noqa: E731
    scol = ctx.scol
    rows_x0 = lay["building"].get("rows", [0, L])[0]
    # hand-placed items and hand-routed runs (they stand off the slab): inside the drawing field of the sheet frame?
    (fx0, fy0), (fx1, fy1) = sh.P(Lb, Bb), sh.P(Rb - PANEL_W, Tb)
    in_frame = lambda x0_, y0_, x1_, y1_: fx0 <= x0_ and x1_ <= fx1 and fy0 <= y0_ and y1_ <= fy1  # noqa: E731
    for m in f["machines"]:
        if m.get("handPlaced"):
            hw, hl = (m["l"] / 2, m["w"] / 2) if m.get("yaw", 0) % 180 else (m["w"] / 2, m["l"] / 2)
            ctx.features.setdefault("handPlacedInFrame", {})[m["tag"]] = in_frame(m["x"] - hw, m["y"] - hl, m["x"] + hw, m["y"] + hl)
    for b in f["belts"] + f["pipes"]:
        if b.get("handRouted") and b.get("points"):
            xs_, ys_ = [q[0] for q in b["points"]], [q[1] for q in b["points"]]
            ctx.features.setdefault("handRoutedInFrame", {})[b["id"]] = in_frame(min(xs_), min(ys_), max(xs_), max(ys_))
    npp = sum(len(m.get("pipeIn") or []) + len(m.get("pipeOut") or []) for m in f["machines"])
    if npp:
        ctx.features["pipePorts"] = ctx.features.get("pipePorts", 0) + npp

    # ---- zones (pale fills first so everything else draws on top)
    for z in sorted(f["zones"], key=lambda z: ZONE_ORDER.index(z["kind"]) if z["kind"] in ZONE_ORDER else 9):
        kind = z["kind"]
        col = ZONE_COL.get(kind, "#f4f4f4")
        loop = [(z["x0"], z["y0"]), (z["x1"], z["y0"]), (z["x1"], z["y1"]), (z["x0"], z["y1"])]
        if kind == "expansion":
            cv.hatch([loop], "A-AREA-ZONE", col)
            hatch45(cv, z["x0"], z["y0"], z["x1"], z["y1"], M(4), "A-AREA-ZONE", "#c4c4c4")
            cv.pline(loop, "A-AREA-ZONE", closed=True, color="#9a9a9a", lt="DASHED")
        else:
            cv.hatch([loop], "A-AREA-ZONE", col)
            if kind == "process":
                cv.pline(loop, "A-AREA-ZONE", closed=True, color="#8fb98a", lw=13)
            elif kind in ("storage", "extraction", "dock", "intake"):
                cv.pline(loop, "A-AREA-ZONE", closed=True, color=tint(ZONE_TXT[kind], 0.5), lw=13)
    # ---- walk pockets
    pockets = walk_pockets(f, L, W)
    for p in pockets:
        cv.hatch([[(a, b), (c, b), (c, d), (a, d)] for a, b, c, d in p["rects"]], "A-WALK", "#f4b4b4")

    # ---- grid
    letters = [ch for ch in "ABCDEFGHJKLMNPQRSTUVWXYZ"]
    gx = [i * 8.0 for i in range(int(round(L / 8)) + 1)]
    gy = [j * 8.0 for j in range(int(round(W / 8)) + 1)]
    gyl = [letters[j] if j < len(letters) else letters[j // len(letters) - 1] + letters[j % len(letters)] for j in range(len(gy))]
    yb, xb, rb = ey1 + M(27.5), ex0 - M(23), M(3.6)
    for i, x in enumerate(gx):
        cv.line((x, -M(2)), (x, yb - rb), "S-GRID")
        cv.circle((x, yb), rb, "S-GRID", lt="Continuous", lw=25)
        cv.text(str(i + 1), x, yb, M(3.2), "S-GRID", "MC", "GA-BOLD")
    for j, y in enumerate(gy):
        cv.line((L + M(2), y), (xb + rb, y), "S-GRID")
        cv.circle((xb, y), rb, "S-GRID", lt="Continuous", lw=25)
        cv.text(gyl[j], xb, y, M(3.2), "S-GRID", "MC", "GA-BOLD")

    # ---- tiles
    ftiles = [t for t in lay.get("tiles", []) if t["floor"] == fid]
    for t in ftiles:
        cv.rect(t["x0"], t["y0"], t["x1"], t["y1"], "X-TILE")

    # ---- walls, openings, doors, glazing
    T2 = WALL_T / 2
    door = f.get("door", {})
    bands = defaultdict(lambda: {"glaz": False, "door": False})
    for wl in f["walls"]:
        key = (wl["side"], wl["a0"], wl["a1"])
        if wl["kind"] == "window":
            bands[key]["glaz"] = True
        if wl["kind"] == "door":
            bands[key]["door"] = True
    sides = {"S": (L, 0.0), "N": (L, W), "W": (W, 0.0), "E": (W, L)}
    hl_open = defaultdict(list)
    for o in f["openings"]:
        if o.get("wall"):
            hl_open[o["wall"]].append(o)

    def wall_rect(side, a, b):
        fixed = sides[side][1]
        if side in "SN":
            return (a, fixed - T2, b, fixed + T2)
        return (fixed - T2, a, fixed + T2, b)

    for side, (length, fixed) in sides.items():
        gaps = []
        for (sd, a0, a1), v in bands.items():
            if sd == side and v["door"]:
                mid = (a0 + a1) / 2 if not (side == "W" and door) else min(max(door.get("y", (a0 + a1) / 2), a0 + 2.2), a1 - 2.2)
                gaps.append((mid - 2.0, mid + 2.0, "door"))
        for o in hl_open.get(side, []):
            gaps.append((o["x"] - 1.0, o["x"] + 1.0, o))
        gaps.sort(key=lambda g: g[0])
        a = -T2 if side in "SN" else 0.0
        end = length + (T2 if side in "SN" else 0.0)
        segs = []
        for g0, g1, _ in gaps:
            if g0 > a:
                segs.append((a, g0))
            a = max(a, g1)
        if a < end:
            segs.append((a, end))
        for a0, a1 in segs:
            r = wall_rect(side, a0, a1)
            cv.fillrect(*r, "A-WALL", "#9c9c9c")
            cv.rect(*r, "A-WALL")
            cv.reserve(r, owner="wall")
        for g0, g1, g in gaps:
            r = wall_rect(side, g0, g1)
            if g == "door":
                # double-leaf door swinging into the building
                inward = {"S": (0, 1), "N": (0, -1), "W": (1, 0), "E": (-1, 0)}[side]
                for hinge, sgn in ((g0, 1), (g1, -1)):
                    hp = (hinge, fixed) if side in "SN" else (fixed, hinge)
                    tipc = (hp[0] + inward[0] * 2.0, hp[1] + inward[1] * 2.0)
                    cv.line(hp, tipc, "A-DOOR", lw=35)
                    closed = (hinge + sgn * 2.0, fixed) if side in "SN" else (fixed, hinge + sgn * 2.0)
                    a_open = math.degrees(math.atan2(inward[1], inward[0]))
                    a_closed = math.degrees(math.atan2(closed[1] - hp[1], closed[0] - hp[0]))
                    lo, hi = sorted((a_open, a_closed))
                    if hi - lo > 180:
                        lo, hi = hi, lo + 360
                    cv.arc(hp, 2.0, lo, hi, "A-DOOR", lw=13)
                for gg in (g0, g1):
                    cv.line(*((gg, fixed - T2), (gg, fixed + T2)) if side in "SN" else ((fixed - T2, gg), (fixed + T2, gg)), "A-WALL")
            else:
                # high-level belt opening: gap in the poche, dashed reveal, tagged in the bus key below
                if side in "SN":
                    cv.line((g0, fixed - T2), (g1, fixed - T2), "A-WALL", lt="HIDDEN", lw=18)
                    cv.line((g0, fixed + T2), (g1, fixed + T2), "A-WALL", lt="HIDDEN", lw=18)
                    cv.line((g0, fixed - T2), (g0, fixed + T2), "A-WALL")
                    cv.line((g1, fixed - T2), (g1, fixed + T2), "A-WALL")
                else:
                    cv.line((fixed - T2, g0), (fixed - T2, g1), "A-WALL", lt="HIDDEN", lw=18)
                    cv.line((fixed + T2, g0), (fixed + T2, g1), "A-WALL", lt="HIDDEN", lw=18)
        for (sd, a0, a1), v in sorted(bands.items()):
            if sd != side or not v["glaz"]:
                continue
            spans = [(a0 + 0.4, a1 - 0.4)]
            for g0, g1, _ in gaps:
                spans = [s for sp in spans for s in ((sp[0], min(sp[1], g0 - 0.2)), (max(sp[0], g1 + 0.2), sp[1])) if s[1] - s[0] > 0.5]
            for s0, s1 in spans:
                if side in "SN":
                    cv.line((s0, fixed), (s1, fixed), "A-GLAZ", lw=30)
                else:
                    cv.line((fixed, s0), (fixed, s1), "A-GLAZ", lw=30)
    for c in f["columns"]:
        r = (c["x"] - COL_W / 2, c["y"] - COL_W / 2, c["x"] + COL_W / 2, c["y"] + COL_W / 2)
        cv.fillrect(*r, "A-COLS", 7)
        cv.reserve(r)

    # ---- stair tower
    if ctx.has_stair:
        ffl = f["ffl"]
        tx0, tx1, ty0, ty1 = st["x0"], st["x1"], st["y0"], st["y1"]
        cv.rect(tx0, ty0, tx1, ty1, "A-FLOR-STRS", lw=35)
        cv.reserve((tx0, ty0, tx1, ty1))
        for ld in st["landings"]:
            if abs(ld["z"] - ffl) < 1e-6:
                cv.fillrect(ld["x0"], ld["y0"], ld["x1"], ld["y1"], "A-FLOR-STRS", "#ece6f5")
                cv.rect(ld["x0"], ld["y0"], ld["x1"], ld["y1"], "A-FLOR-STRS")
                cv.text(f"FFL +{ffl:.1f}", (ld["x0"] + ld["x1"]) / 2, (ld["y0"] + ld["y1"]) / 2, M(1.8), "A-FLOR-STRS", "MC", "GA-NARROW")
            elif ffl < ld["z"] <= ffl + st["flightRise"] + 1e-6:
                cv.rect(ld["x0"], ld["y0"], ld["x1"], ld["y1"], "A-FLOR-STRS", lt="HIDDEN", lw=18)
                cv.text(f"+{ld['z'] - ffl:.1f}", (ld["x0"] + ld["x1"]) / 2, (ld["y0"] + ld["y1"]) / 2, M(1.6), "A-FLOR-STRS", "MC", "GA-NARROW", color="#777777")
        for fl in st["flights"]:
            up = abs(fl["z0"] - ffl) < 1e-6
            dn = abs(fl["z1"] - ffl) < 1e-6
            if not (up or dn):
                continue
            ya, yb2 = fl["yFrom"], fl["yTo"]
            n = 8
            cut = 0.4 if up else 1.0
            for i in range(n + 1):
                y = ya + (yb2 - ya) * i / n
                vis = (i / n) <= cut + 1e-6
                cv.line((fl["x0"] + 0.15, y), (fl["x1"] - 0.15, y), "A-FLOR-STRS", lw=13, lt=None if vis else "HIDDEN")
            cv.line((fl["x0"], ya), (fl["x0"], yb2), "A-FLOR-STRS")
            cv.line((fl["x1"], ya), (fl["x1"], yb2), "A-FLOR-STRS")
            xm = (fl["x0"] + fl["x1"]) / 2
            if up:
                yc = ya + (yb2 - ya) * cut
                cv.line((fl["x0"], yc - 0.5 * math.copysign(1, yb2 - ya)), (fl["x1"], yc + 0.5 * math.copysign(1, yb2 - ya)), "A-FLOR-STRS", lw=25)
                cv.line((xm, ya + 0.3 * math.copysign(1, yb2 - ya)), (xm, yb2), "A-FLOR-STRS", lw=18)
                cv.arrow((xm, yb2), (0, yb2 - ya), M(2.2), "A-FLOR-STRS")
                cv.text("UP", xm + 0.25, ya + (yb2 - ya) * 0.2, M(1.7), "A-FLOR-STRS", "ML", "GA-NBOLD")
            else:
                cv.line((xm, yb2), (xm, ya), "A-FLOR-STRS", lw=18)
                cv.arrow((xm, ya), (0, ya - yb2), M(2.2), "A-FLOR-STRS")
                cv.text("DN", xm + 0.25, ya + (yb2 - ya) * 0.75, M(1.7), "A-FLOR-STRS", "ML", "GA-NBOLD")
        cv.line(((tx0 + tx1) / 2, ty0 + 4.0), ((tx0 + tx1) / 2, ty1 - 4.0), "A-FLOR-STRS", lw=25)   # centre rail
        rail = [(tx1 - 0.15, door.get("y", ty0) - 2.2), (tx1 - 0.15, ty0 + 0.15), (tx0 + 0.15, ty0 + 0.15), (tx0 + 0.15, ty1 - 0.15),
                (tx1 - 0.15, ty1 - 0.15), (tx1 - 0.15, door.get("y", ty0) + 2.2)]
        cv.pline(rail, "A-FLOR-STRS", lw=13, color="#6b6b6b")
        cv.text("STAIR TOWER", tx0 - M(2.6), (ty0 + ty1) / 2, M(2.2), "A-FLOR-STRS", "MC", "GA-BOLD", rot=90)

    # ---- railway track (under the stations)
    draw_rails(cv, ctx, f, M)

    # ---- equipment
    unreach = set(f.get("walk", {}).get("unreachable", []))
    for m in f["machines"]:
        bn = machine_block(doc, m, ctx, k)
        mlayer = "M-EQPM-HAND" if m.get("handPlaced") else "M-EQPM"
        ref = cv.msp.add_blockref(bn, (m["x"], m["y"]), dxfattribs={"layer": mlayer, "rotation": m.get("yaw", 0)})
        vals = machine_attribs(ctx, m)
        item_h = min(2.0 * k, 0.15 * m["l"], 0.88 * m["w"] / max(tw(vals["ITEM"], 1, "GA-NARROW"), 0.1))
        ref.add_auto_attribs(vals)
        for a in ref.attribs:
            a.dxf.layer = mlayer
            if a.dxf.tag == "ITEM":
                a.dxf.height = item_h
            elif a.dxf.tag == "HAND":
                a.dxf.height = min(1.5 * k, 0.1 * m["l"], 0.88 * m["w"] / max(tw(vals["HAND"], 1, "GA-NARROW"), 0.1))
            upright(a)
        hw, hl = m["w"] / 2, m["l"] / 2
        if m.get("yaw", 0) % 180:
            hw, hl = hl, hw
        cv.reserve((m["x"] - hw, m["y"] - hl, m["x"] + hw, m["y"] + hl))
        if m["tag"] in unreach:
            cv.cloud(m["x"] - hw - 1, m["y"] - hl - 1, m["x"] + hw + 1, m["y"] + hl + 1, "A-WALK", "#d62728", 2.0)

    def stream_of_lane(lane):
        return lane_stream.get(lane)

    lane_stream = {b["id"]: b["stream"] for b in f["belts"]}
    lane_stream.update({b["laneStream"]: b["stream"] for b in f["belts"] if b.get("laneStream") and b["laneStream"] not in lane_stream})
    for lf in f["lifts"]:
        sid = ctx.by_item.get(lf.get("item"), {}).get("id")
        cv.msp.add_blockref("LIFT-DROP" if lf["kind"] == "drop" else "LIFT-RISE", (lf["x"], lf["y"]), dxfattribs=cv.at("M-CONV-LIFT", color=scol.get(sid)))
        cv.reserve((lf["x"] - LIFT / 2, lf["y"] - LIFT / 2, lf["x"] + LIFT / 2, lf["y"] + LIFT / 2))
    for nd in f["nodes"]:
        sid = nd.get("stream") or stream_of_lane(nd.get("lane"))
        cv.msp.add_blockref("NODE-SPLIT" if nd["kind"] == "splitter" else "NODE-MERGE", (nd["x"], nd["y"]),
                            dxfattribs={**cv.at("M-CONV-NODE", color=scol.get(sid)), "elevation": 0})
        cv.reserve((nd["x"] - NODE / 2, nd["y"] - NODE / 2, nd["x"] + NODE / 2, nd["y"] + NODE / 2), hard=False)

    # ---- risers and floor holes
    rack = {}
    for rz in f["risers"]:
        rack.setdefault(rz["stream"], {"x": rz["x"], "y": rz["y"], "riser": [], "hole": None})["riser"].append(rz)
    below = lay["floors"][fi - 1]["risers"] if fi > 0 else []
    for o in f["openings"]:
        if o.get("slab"):
            d = rack.setdefault(o["stream"], {"x": o["x"], "y": o["y"], "riser": [], "hole": None})
            d["hole"] = next((r for r in below if r["stream"] == o["stream"]), {"dir": "up"})
    for sid, d in sorted(rack.items()):
        col = scol.get(sid)
        cv.msp.add_blockref("RISER", (d["x"], d["y"]), dxfattribs=cv.at("M-CONV-RISR", color=col))
        if d["hole"] is not None:
            cv.rect(d["x"] - 1.45, d["y"] - 1.45, d["x"] + 1.45, d["y"] + 1.45, "M-CONV-RISR", color=col, lt="HIDDEN", lw=18)
        dirs = {r["dir"] for r in d["riser"]} | ({d["hole"]["dir"]} if d["hole"] else set())
        ya = d["y"] + LIFT / 2 + 0.25
        if "up" in dirs:
            cv.solid([(d["x"] - 0.7, ya), (d["x"] + 0.7, ya), (d["x"], ya + 1.3)], "M-CONV-RISR", col)
        if "down" in dirs:
            cv.solid([(d["x"] - 0.7, ya + 1.3), (d["x"] + 0.7, ya + 1.3), (d["x"], ya)], "M-CONV-RISR", col)
        cv.reserve((d["x"] - 1.5, d["y"] - 1.5, d["x"] + 1.5, d["y"] + 1.5 + 1.6))

    # ---- power
    poles = {p["id"]: p for p in f["power"]["poles"]}
    mpos = {m["tag"]: m for m in f["machines"]}
    for a, b in f["power"]["lines"]:
        pa, pb = poles.get(a) or mpos.get(a), poles.get(b) or mpos.get(b)
        if not pa or not pb or a.split("-")[0] != fid and a in poles is False:
            continue
        p, q = [pa["x"], pa["y"]], [pb["x"], pb["y"]]
        for end, other, src in ((q, p, pb), (p, q, pa)):
            if "tag" in src:   # clip the wire at the machine outline
                hw, hl = src["w"] / 2, src["l"] / 2
                dx, dy = other[0] - end[0], other[1] - end[1]
                tmax = min([hw / abs(dx) if abs(dx) > 1e-9 else 1e9, hl / abs(dy) if abs(dy) > 1e-9 else 1e9])
                if tmax < 1:
                    end[0], end[1] = end[0] + dx * tmax, end[1] + dy * tmax
        cv.line(tuple(p), tuple(q), "E-POWR", lw=13)
    for p in f["power"]["poles"]:
        cv.msp.add_blockref("POWER-RISER" if p.get("riser") else "POWER-POLE", (p["x"], p["y"]), dxfattribs=cv.at("E-POWR"))
        cv.reserve((p["x"] - 0.6, p["y"] - 0.6, p["x"] + 0.6, p["y"] + 0.6))
        if p.get("riser"):
            cv.place(f"{p['id']} PWR RISER", [(p["x"] + 0.9, p["y"], "ML", 0), (p["x"], p["y"] + 1.0, "BC", 0), (p["x"] + 0.9, p["y"] + 1.2, "BL", 0)],
                     M(1.6), "E-POWR", "GA-NARROW", color="#9a6f00")

    # ---- conveyors (overhead, dashed)
    lane_labels, trunks = [], []
    for b in f["belts"]:
        pts = []
        for p in b["points"]:
            if not pts or abs(pts[-1][0] - p[0]) > 1e-6 or abs(pts[-1][1] - p[1]) > 1e-6:
                pts.append((p[0], p[1]))
        if len(pts) < 2:
            continue
        col = scol.get(b["stream"])
        heavy = b["kind"] in ("lane-in", "lane-out", "bus", "intake", "dispatch")
        if b.get("handRouted"):       # routed by hand on site (terrain): phantom line on its own layer
            cv.pline(pts, "M-CONV-HAND", color=col, lw=50, lt="PHANTOM", elevation=max(p[2] for p in b["points"]))
        elif b["kind"] == "trunk":      # modular E-W trunk: heavy long-dash line so it reads apart from lanes and buses
            cv.pline(pts, "M-CONV-OVHD", color=col, lw=70, lt="DASHED", elevation=max(p[2] for p in b["points"]))
            trunks.append((b, pts))
        else:
            cv.pline(pts, "M-CONV-OVHD", color=col, lw=50 if heavy else 25, elevation=max(p[2] for p in b["points"]))
        for p, q in zip(pts, pts[1:]):
            cv.reserve((min(p[0], q[0]) - 0.25, min(p[1], q[1]) - 0.25, max(p[0], q[0]) + 0.25, max(p[1], q[1]) + 0.25), hard=False, owner=b["id"])
        if b["kind"] in ("lane-in", "lane-out"):
            if not ctx.streams.get(b["stream"], {}).get("auto"):
                lane_labels.append(b)
            seg = max(zip(pts, pts[1:]), key=lambda pq: abs(pq[1][0] - pq[0][0]) if abs(pq[1][1] - pq[0][1]) < 1e-6 else -1)
            (xa, ya), (xb2, _) = seg
            d = 1 if xb2 > xa else -1
            if b["kind"] == "lane-in":
                tip = (min(xa, xb2) + 2.6 if d > 0 else max(xa, xb2) - 2.6, ya)
            else:
                tip = (min(xa, xb2) + 1.2, ya) if d < 0 else (max(xa, xb2) - 1.2, ya)
            cv.arrow(tip, (d, 0), M(2.4), "M-CONV-OVHD", col)
        elif b["kind"] == "bus":
            (x_, ya), (_, yb_) = pts[0], pts[-1]
            if abs(yb_ - ya) > 4:
                d = 1 if yb_ > ya else -1
                cv.arrow((x_, ya + d * 2.6), (0, d), M(2.4), "M-CONV-OVHD", col)
        elif b["kind"] in ("intake", "dispatch"):
            (x_, ya), (_, yb_) = pts[0], pts[-1]
            cv.arrow((x_, yb_), (0, 1 if yb_ > ya else -1), M(2.0), "M-CONV-OVHD", col)
        elif b["kind"] == "trunk":
            (xa, ya), (xb2, yb2) = pts[-2], pts[-1]
            dd = (xb2 - xa, yb2 - ya)
            if math.hypot(*dd) > 3:
                cv.arrow(pts[-1], dd, M(2.6), "M-CONV-OVHD", col)
        else:                         # facility belts (handoff, connector, collector ...): arrow at the delivery end
            (xa, ya), (xb2, yb2) = pts[-2], pts[-1]
            dd = (xb2 - xa, yb2 - ya)
            if math.hypot(*dd) > 3:
                cv.arrow(pts[-1], dd, M(2.2), "M-CONV-OVHD", col)

    # ---- pipes and fluid nodes, station docks, facility ports
    draw_fluids(cv, ctx, f, M, warnings)
    draw_ports_docks(cv, ctx, f, fi, M)
    if fi == 0:
        for tag_, wx_, wy_, _ in ctx.gwarn:            # located gate warnings: amber ring + tag (text in the notes)
            if tag_:
                cv.circle((wx_, wy_), M(2.6), "G-ANNO-WARN", lw=50)
                cv.circle((wx_, wy_), M(3.3), "G-ANNO-WARN", lw=18)
                cv.reserve((wx_ - M(3.4), wy_ - M(3.4), wx_ + M(3.4), wy_ + M(3.4)), hard=False, owner=tag_)

    # ---- couplings
    fcpl = [c for c in ctx.cpl if c["floor"] == fid and c["kind"] != "lift"]   # lift couplings are listed in the riser key
    for c in fcpl:
        x, y = c["x"], c["y"]
        if c["kind"] == "lift":
            x, y = x + 1.9, y - 0.9
        c["_pt"] = (x, y)
        cv.msp.add_blockref("COUPLING", (x, y), dxfattribs=cv.at("X-CPLG", color=CPL_COL.get(c["kind"], "#e65100")))
        cv.reserve((x - 0.9, y - 0.9, x + 0.9, y + 0.9))

    # ---- dimensions
    dim_at = {"layer": "A-ANNO-DIMS"}
    yd1, yd2, yd3 = ey1 + M(7), ey1 + M(13), ey1 + M(19)
    core, hdr = lay["building"].get("core", [0, 0]), lay["building"].get("header", [0, 0])
    rows_r = lay["building"].get("rows", [hdr[1], L])
    chain = [(0.0, core[1], "CORE <>"), (core[1], hdr[1], "HEADER <>"), (hdr[1], rows_r[1], "PROCESS ROWS <>"), (rows_r[1], L, "END <>")]
    if ctx.fkind != "production" and not f["rows"]:
        chain = []
    for a, b, t in chain:
        if b - a > 1e-6:
            cv.msp.add_linear_dim(base=(a, yd1), p1=(a, W), p2=(b, W), text=t if tw(t, M(2.5)) < (b - a) * 0.95 else "<>", dimstyle="GA-DIM", dxfattribs=dim_at).render()
    for x0_, x1_ in zip(gx, gx[1:]):
        cv.msp.add_linear_dim(base=(x0_, yd2), p1=(x0_, W), p2=(x1_, W), dimstyle="GA-DIM", dxfattribs=dim_at).render()
    cv.msp.add_linear_dim(base=(0, yd3), p1=(0, W), p2=(L, W), text="<> OVERALL", dimstyle="GA-DIM", dxfattribs=dim_at).render()
    xd1, xd2 = ex0 - M(8), ex0 - M(15)
    for y0_, y1_ in zip(gy, gy[1:]):
        cv.msp.add_linear_dim(base=(xd1, y0_), p1=(0, y0_), p2=(0, y1_), angle=90, dimstyle="GA-DIM", dxfattribs=dim_at).render()
    cv.msp.add_linear_dim(base=(xd2, 0), p1=(0, 0), p2=(0, W), angle=90, text="<> OVERALL", dimstyle="GA-DIM", dxfattribs=dim_at).render()
    cv.reserve((ex0 - M(30), ey0 - M(3), ex0 - M(1), ey1 + M(3)))
    cv.reserve((ex0 - M(2), ey1 + M(1), ex1 + M(2), ey1 + M(31)))

    # ---- bus / riser key below the south wall (doubles as the intake / dispatch opening tags)
    ybase = ey0 - south * k + M(7)
    for x, txt, sid in keys:
        col = scol.get(sid)
        bb = cv.text(txt, x, ybase, M(KEY_H), "M-CONV-OVHD", "ML", "GA-NARROW", rot=90, color=col)
        cv.line((x, bb[3] + M(0.8)), (x, -T2 - 0.2), "M-CONV-OVHD", color=col, lt="DOT", lw=18)
    if keys:
        xs = [x for x, _, _ in keys]
        cv.text("HEADER BUS / RISER KEY  (stream · item · rate · tier · riser route; riser couplings in the stream table)", min(xs) - M(2), ybase - M(3.4), M(2.2), "A-ANNO-TEXT", "ML", "GA-BOLD")

    # ---- row callouts east of the building
    last_bottom = None
    for c in sorted(callouts, key=lambda c: -c["yc"]):
        hs = [h * 1.55 for _, h, _ in c["lines"]]
        gh = M(sum(hs))
        top = c["yc"] + gh / 2
        if last_bottom is not None and top > last_bottom - M(2):
            top = last_bottom - M(2)
        y = top
        xt = L + M(7)
        for (t, h, s), hh in zip(c["lines"], hs):
            y -= M(hh)
            cv.text(t, xt, y + M(hh) * 0.5, M(h), "A-AREA-ZONE", "ML", s, color=ZONE_TXT["process"] if s != "GA-BOLD" else None)
        last_bottom = y
        ly = top - M(hs[0]) * 0.5
        cv.pline([(xt - M(1), ly), (L + M(3), ly), (L + M(1.5), c["yc"]), (c["x_end"] + 0.6, c["yc"])], "A-AREA-ZONE", color="#6c8f63", lw=18)
        cv.circle((c["x_end"] + 0.6, c["yc"]), M(0.6), "A-AREA-ZONE", color="#6c8f63")

    # ---- tile labels
    for t in sorted(ftiles, key=lambda t: t["placeOrder"]):
        if t["row"] == "ST":
            continue
        l1, l2 = t["id"], (f"place #{t['placeOrder']} · {ctx.tile_cpl.get(t['id'], 0)} cpl" if ctx.designer
                           else f"build #{t['placeOrder']} · {ctx.tile_cpl.get(t['id'], 0)} edge")
        h1, h2 = M(3.0), M(1.9)
        w = max(tw(l1, h1, "GA-BOLD"), tw(l2, h2, "GA-NARROW")) + M(2.4)
        gh = h1 * 1.25 + h2 * 1.4 + M(1.6)
        inset = M(3.0)
        xm, ym = (t["x0"] + t["x1"]) / 2, (t["y0"] + t["y1"]) / 2
        cands = [(xm, ym + gh / 2), (t["x0"] + inset + w / 2, t["y1"] - inset), (t["x1"] - inset - w / 2, t["y1"] - inset),
                 (t["x0"] + inset + w / 2, t["y0"] + inset + gh), (t["x1"] - inset - w / 2, t["y0"] + inset + gh),
                 (xm, t["y1"] - inset), (xm, t["y0"] + inset + gh)]
        cands += [(t["x0"] + (t["x1"] - t["x0"]) * fx, t["y0"] + (t["y1"] - t["y0"]) * fy + gh / 2) for fy in (0.75, 0.25, 0.5) for fx in (0.25, 0.75)]
        placed = None
        for soft in (True, False):
            for x, ytop in cands:
                bb = (x - w / 2, ytop - gh, x + w / 2, ytop)
                if inside(bb, (t["x0"] + M(1), t["y0"] + M(1), t["x1"] - M(1), t["y1"] - M(1))) and not cv.hit(grow(bb, M(0.6)), soft):
                    placed = (x, ytop)
                    break
            if placed:
                break
        if not placed:
            placed = cands[0]
            cv.overlaps += 1
        x, ytop = placed
        cv.rect(x - w / 2, ytop - gh, x + w / 2, ytop, "X-TILE", lt="Continuous", lw=25)
        cv.reserve((x - w / 2, ytop - gh, x + w / 2, ytop))
        cv.text(l1, x, ytop - M(0.8) - h1 * 0.6, h1, "X-TILE", "MC", "GA-BOLD", reserve=False)
        cv.text(l2, x, ytop - M(0.8) - h1 * 1.25 - h2 * 0.7, h2, "X-TILE", "MC", "GA-NARROW", reserve=False)
    for t in lay.get("tiles", []):
        if t["floor"] == fid and t["row"] == "ST":
            cv.place(f"{t['id']} #{t['placeOrder']}", [(t["x0"] + 0.2, t["y1"] + M(1.2), "BL", 0), (t["x0"], t["y0"] - M(1.2), "TL", 0)], M(2.0), "X-TILE", "GA-NBOLD")

    # ---- lane labels (stream · item · rate · tier) on the free part of each lane
    order = sorted(lane_labels, key=lambda b: (b["points"][0][1], b["id"]))
    for b in order:
        pts = [(p[0], p[1]) for p in b["points"]]
        seg = max(zip(pts, pts[1:]), key=lambda pq: abs(pq[1][0] - pq[0][0]) if abs(pq[1][1] - pq[0][1]) < 1e-6 else -1)
        (xa, ly), (xb2, _) = seg
        lo, hi = min(xa, xb2), max(xa, xb2)
        h = M(2.1)
        texts = [f"{b['stream']} {b['item']} · {fmt(b['rate'])}/min {b['tier']}", f"{b['stream']} · {fmt(b['rate'])}/min {b['tier']}", b["stream"]]
        done = False
        for ti, s in enumerate(texts):
            w = tw(s, h, "GA-NARROW")
            xs = []
            x = lo + 3.6
            while x + w <= hi - 0.6:
                xs.append(x)
                x += 0.5
            pref = rows_x0 - w * 0.5
            xs.sort(key=lambda v: (abs(v - pref), v))
            cands = [(x, ly + M(0.7), "BL", 0) for x in xs[:60]] + [(x, ly - M(0.7), "TL", 0) for x in xs[:60]]
            if cands and cv.place(s, cands, h, "M-CONV-OVHD", "GA-NARROW", scol.get(b["stream"]), pad=M(0.35), ignore=(b["id"],), force=False,
                                  soft_first=ti == 0):
                done = True
                break
        if not done:
            warnings.append(f"ga-{fid}: no room for the label of {b['id']}")

    facility_labels(cv, ctx, f, fi, M, warnings)

    # ---- trunk labels (modular): one per trunk line, on its longest E-W run
    for b, pts in sorted(trunks, key=lambda t: (t[1][0][1], t[0]["id"])):
        segs = [(p_, q_) for p_, q_ in zip(pts, pts[1:]) if abs(q_[1] - p_[1]) < 1e-6]
        if not segs:
            continue
        (xa, ly), (xb2, _) = max(segs, key=lambda pq: abs(pq[1][0] - pq[0][0]))
        lo, hi = min(xa, xb2), max(xa, xb2)
        h = M(2.0)
        row = f"TRUNK {b['tileRow']} · " if b.get("tileRow") else ""
        texts = [f"{row}{b['stream']} {b['item']} · {fmt(b['rate'])}/min {b['tier']}", f"{b['stream']} {b['item']} · {fmt(b['rate'])}/min",
                 f"{b['stream']} · {fmt(b['rate'])}/min", b["stream"]]
        for ti, t_ in enumerate(texts):
            w = tw(t_, h, "GA-NARROW")
            xs = [lo + 1.0 + 0.5 * i for i in range(int(max(0.0, hi - lo - w - 2.0) / 0.5) + 1)] if hi - lo > w + 2.0 else []
            cands = [(x, ly + M(0.6), "BL", 0) for x in xs[:80]] + [(x, ly - M(0.6), "TL", 0) for x in xs[:80]]
            cands += [(hi + 1.2, ly, "ML", 0), (lo - 1.2, ly, "MR", 0)]
            if cv.place(t_, cands, h, "M-CONV-OVHD", "GA-NARROW", scol.get(b["stream"]), pad=M(0.3), ignore=(b["id"],), force=False,
                        soft_first=ti == 0):
                break
        else:
            warnings.append(f"ga-{fid}: no room for the label of {b['id']}")

    # ---- coupling labels: runs of 3+ couplings along one cut line share a label ("C-126…131")
    for grp in coupling_groups(fcpl):
        h = M(1.8)
        d1 = 1.1
        col = {"power": "#9a6f00", "pipe": "#1565c0", "rail": "#5d4037"}.get(grp[0]["kind"], "#e65100")
        pts = [c["_pt"] for c in grp]
        lab = id_list([c["id"] for c in grp])
        if len(grp) == 1:
            (x, y), = pts
            # corners first: they keep the text off both the cut line and the belt
            near = [(x + d1, y + d1 * 0.7, "BL"), (x + d1, y - d1 * 0.7, "TL"), (x - d1, y + d1 * 0.7, "BR"), (x - d1, y - d1 * 0.7, "TR"),
                    (x + d1, y, "ML"), (x - d1, y, "MR"), (x, y + d1, "BC"), (x, y - d1, "TC")]
            ends = [(x, y)]
        elif abs(pts[0][0] - pts[-1][0]) < 1e-6:          # vertical run on an x-cut
            x, ya, yb = pts[0][0], min(p_[1] for p_ in pts), max(p_[1] for p_ in pts)
            near = [(x + 0.7 * d1, yb + d1, "BL"), (x - 0.7 * d1, yb + d1, "BR"), (x + 0.7 * d1, ya - d1, "TL"), (x - 0.7 * d1, ya - d1, "TR"),
                    (x + d1, (ya + yb) / 2, "ML"), (x - d1, (ya + yb) / 2, "MR"), (x, yb + d1, "BC"), (x, ya - d1, "TC")]
            ends = [(x, yb), (x, ya)]
        else:                                               # horizontal run on a y-cut
            y, xa, xb = pts[0][1], min(p_[0] for p_ in pts), max(p_[0] for p_ in pts)
            near = [(xb + d1, y + 0.7 * d1, "BL"), (xa - d1, y + 0.7 * d1, "BR"), (xb + d1, y - 0.7 * d1, "TL"), (xa - d1, y - 0.7 * d1, "TR"),
                    ((xa + xb) / 2, y + d1, "BC"), ((xa + xb) / 2, y - d1, "TC"), (xb + d1, y, "ML"), (xa - d1, y, "MR")]
            ends = [(xb, y), (xa, y)]
        far = []
        for ex_, ey_ in ends:
            for dd in (2.4, 3.6, 5.0):
                far += [(ex_ + dd, ey_ + dd * 0.6, "BL"), (ex_ - dd, ey_ + dd * 0.6, "BR"), (ex_ + dd, ey_ - dd * 0.6, "TL"), (ex_ - dd, ey_ - dd * 0.6, "TR"),
                        (ex_ + dd, ey_, "ML"), (ex_ - dd, ey_, "MR")]
        done = False
        for soft in (True, False):
            for i, (cx_, cy_, al) in enumerate(near + far):
                b = tbox(lab, cx_, cy_, h, al, "GA-NBOLD")
                if cv.hit(grow(b, M(0.2)), soft):
                    continue
                cv.text(lab, cx_, cy_, h, "X-CPLG", al, "GA-NBOLD", color=col)
                if i >= len(near):
                    ex = b[0] if al[1] == "L" else b[2]
                    ey = (b[1] + b[3]) / 2
                    ax_, ay_ = min(ends, key=lambda e: math.hypot(e[0] - ex, e[1] - ey))
                    cv.line((ax_, ay_), (ex, ey), "X-CPLG", color=col, lw=13)
                done = True
                break
            if done:
                break
        if not done:
            cv.overlaps += 1
            cv.text(lab, near[0][0], near[0][1], h, "X-CPLG", near[0][2], "GA-NBOLD", color=col)

    # ---- zone labels, walk markers (big expansion labels first, then the narrow header / core strips)
    for z in sorted(f["zones"], key=lambda z: z["kind"] != "expansion"):
        if z["kind"] == "process" and (f["rows"] or not z.get("label")):    # process rows are named by the row callouts
            continue
        zw, zh = z["x1"] - z["x0"], z["y1"] - z["y0"]
        lab = re.sub(r"(\d) M\b", r"\1 m", z["label"].upper())          # keep the metre symbol lower-case
        xm, ym = (z["x0"] + z["x1"]) / 2, (z["y0"] + z["y1"]) / 2
        if ctx.fkind != "production" and not f["rows"] and z["kind"] != "expansion":   # facility zones: label inside, along an edge
            words = lab.split()
            variants = [lab] + ([lab.split(":")[0]] if ":" in lab else []) + [" ".join(words[:n]) for n in (3, 2) if n < len(words)]
            zt = ZONE_TXT.get(z["kind"], "#555555")
            done = False
            for h in (M(2.4), M(2.0), M(1.7)):
                xs_h = sorted([z["x0"] + zw * t / 40 for t in range(1, 40)], key=lambda v: (abs(v - xm), v))
                cand = ([(xx, z["y1"] - 1.0 * h - 0.4, "MC", 0) for xx in xs_h] + [(xx, z["y0"] + 1.0 * h + 0.4, "MC", 0) for xx in xs_h]
                        + [(xx, z["y0"] + zh * t / 10, "MC", 0) for t in (5, 3, 7, 2, 8) for xx in xs_h[:12]])
                if zh > 2.5 * zw:
                    ys_v = sorted([z["y0"] + zh * t / 40 for t in range(1, 40)], key=lambda v: (abs(v - ym), v))
                    cand = [(z["x0"] + 1.0 * h + 0.4, yy, "MC", 90) for yy in ys_v] + [(z["x1"] - 1.0 * h - 0.4, yy, "MC", 90) for yy in ys_v] + cand
                if any(cv.place(v, cand, h, "A-AREA-ZONE", "GA-BOLD", zt, pad=0.3 * h, within=(z["x0"], z["y0"], z["x1"], z["y1"]), force=False,
                                soft_first=mode) for mode in ("strict", False) for v in variants):
                    done = True
                    break
            if not done:       # nothing fits inside: just outside the zone edge (above, then below), still clear of everything else
                xs_h = sorted([z["x0"] + zw * t / 20 for t in range(0, 21)], key=lambda v: (abs(v - xm), v))
                for h in (M(2.0), M(1.7)):
                    cand = [(xx, z["y1"] + 0.6 * h + 0.3, "BC", 0) for xx in xs_h] + [(xx, z["y0"] - 0.6 * h - 0.3, "TC", 0) for xx in xs_h]
                    if any(cv.place(v, cand, h, "A-AREA-ZONE", "GA-BOLD", zt, pad=0.3 * h, force=False, soft_first=mode)
                           for mode in ("strict", False) for v in variants):
                        done = True
                        break
            if not done:
                warnings.append(f"ga-{fid}: no room for the label of zone '{z['label'][:40]}'")
            continue
        if z["kind"] == "expansion":
            h = min(M(4.0), zh * 0.35)
            cand = sorted([(z["x0"] + zw * i / 8, z["y0"] + zh * j / 8, "MC", 0) for i in range(1, 8) for j in range(1, 8)],
                          key=lambda c: (abs(c[1] - ym) + 0.5 * abs(c[0] - xm), c[0], c[1]))
            if not cv.place(lab, cand, h, "A-AREA-ZONE", "GA-BOLD", "#8a8a8a", within=(z["x0"], z["y0"], z["x1"], z["y1"]), force=False):
                cv.place(lab, cand, h * 0.75, "A-AREA-ZONE", "GA-BOLD", "#8a8a8a")
        else:
            h = M(2.6)
            ys = sorted([z["y0"] + zh * t / 40 for t in range(3, 38)], key=lambda v: (abs(v - ym), v))
            busx = [s["x"] for s in lay["streams"] if s["span"][0] <= fi <= s["span"][1] and "x" in s and z["x0"] < s["x"] < z["x1"]]
            xs_ = [xm]
            if busx and z["kind"] == "header":
                bs = sorted(busx)
                mids = [(a_ + b_) / 2 for a_, b_ in zip(bs, bs[1:]) if b_ - a_ > 2.0]
                xs_ = [(max(busx) + z["x1"]) / 2] + sorted(mids, key=lambda v: (abs(v - xm), v)) + [xm]
                h = M(2.3)
            sweep = [z["x0"] + 0.5 * i for i in range(2, int(zw * 2) - 1)]
            xs_ += sorted((v for v in sweep if all(abs(v - u) > 0.3 for u in xs_)), key=lambda v: (abs(v - xs_[0]), v))
            cand = [(xx, y, "MC", 90) for xx in xs_ for y in ys]
            if zw > 1.5 * zh:                       # E-W strip (modular trunk): label along the strip
                h = min(M(2.3), zh * 0.3)
                xs_h = sorted([z["x0"] + zw * t / 40 for t in range(3, 38)], key=lambda v: (abs(v - xm), v))
                cand = [(xx, y, "MC", 0) for y in (ym, ym - zh * 0.3, ym + zh * 0.3) for xx in xs_h]
            if z["kind"] == "process":              # facility hall zone: label along its top or bottom edge
                h = M(2.4)
                xs_h = sorted([z["x0"] + zw * t / 40 for t in range(3, 38)], key=lambda v: (abs(v - xm), v))
                cand = [(xx, y, "MC", 0) for y in (z["y1"] - 1.2 * h, z["y0"] + 1.2 * h) for xx in xs_h]
            words = lab.replace("(", "").replace(")", "").split()
            if any(ch.isdigit() for ch in words[-1]):          # 'LOCAL HEADER T2': keep the id, drop leading words
                variants = [lab] + [" ".join(words[n:]) for n in range(1, len(words))]
            else:                                              # 'DISTRIBUTION HEADER (OVERHEAD)': drop trailing words
                variants = [lab] + [" ".join(words[:n]) for n in range(len(words) - 1, 0, -1)]
            zt = ZONE_TXT.get(z["kind"])
            if not any(cv.place(v, cand, h, "A-AREA-ZONE", "GA-BOLD", zt, pad=0.4 * h, force=False, soft_first=mode) for mode in ("strict", False) for v in variants):
                cv.place(variants[-1], cand, h, "A-AREA-ZONE", "GA-BOLD", ZONE_TXT.get(z["kind"]))
    if door:
        dx, dy = 1.8, door["y"]
        cv.circle((dx, dy), 0.9, "A-WALK", lw=35)
        cv.arrow((dx + 2.6, dy), (1, 0), M(2.2), "A-WALK", "#2e9e44")
        cv.line((dx + 0.9, dy), (dx + 2.6 - M(2.2), dy), "A-WALK", lw=35)
        cv.reserve((dx - 1, dy - 1, dx + 2.6, dy + 1))
        cv.place("WALK START", [(dx, dy + 1.4, "BL", 0), (dx, dy - 1.4, "TL", 0), (dx + 3.0, dy, "ML", 0)], M(1.8), "A-WALK", "GA-NBOLD", "#2e9e44")
    for m in f["machines"]:
        if m["tag"] in unreach:
            cv.place("UNREACHABLE", [(m["x"], m["y"] + m["l"] / 2 + 1.6, "BC", 0), (m["x"], m["y"] - m["l"] / 2 - 1.6, "TC", 0)], M(2.0), "A-WALK", "GA-NBOLD", "#d62728")
    if pockets:
        big = max(pockets, key=lambda p: p["area"])
        r0 = big["rects"][0]
        dtxt = f"DEAD FLOOR ({sum(p['area'] for p in pockets):.0f} m² unreachable)"
        dc = [(r0[0], r0[3] + 0.8, "BL", 0), (r0[0], r0[1] - 0.8, "TL", 0), (r0[2], r0[3] + 0.8, "BR", 0), (r0[2], r0[1] - 0.8, "TR", 0),
              (r0[2] + 0.8, (r0[1] + r0[3]) / 2, "ML", 0), (r0[0] - 0.8, (r0[1] + r0[3]) / 2, "MR", 0)]
        dc += [(r0[0] + dd * sx_, (r0[3] + 0.8 + dd) if sy_ > 0 else (r0[1] - 0.8 - dd), "BL" if sy_ > 0 else "TL", 0)
               for dd in (2.0, 4.0, 6.0) for sx_ in (0, 1, -1) for sy_ in (1, -1)]
        if not cv.place(dtxt, dc, M(1.8), "A-WALK", "GA-NARROW", "#c62828", force=False):
            cv.place(f"DEAD FLOOR {sum(p['area'] for p in pockets):.0f} m²", dc, M(1.6), "A-WALK", "GA-NARROW", "#c62828")

    # ---- side panel
    info = ctx.info(f"GA PLAN - {fid} {ctx.kind_title(f['name'])}" + (" - TYPICAL CELL" if ctx.cells > 1 else ""), f"{ctx.code}-A-1{fi + 1:02d}", fi + 1,
                    f"1:{scale} @ {sname}")
    ga_panel(sh, ctx, f, fi, Rb - PANEL_W, Bb, Rb, Tb, info, pockets)

    name = f"ga-{fid}"
    rec = save_dxf(doc, os.path.join(outdir, name + ".dxf"), summary, warnings)
    rec.update({"sheet": sname, "scale": f"1:{scale}", "labelOverlaps": cv.overlaps})
    render(doc, sh.box(), (swd, sht), os.path.join(outdir, name + ".png"), os.path.join(outdir, name + ".svg"))
    summary["files"] += [name + ".dxf", name + ".png", name + ".svg"]


def ga_panel(sh, ctx, f, fi, x0, y0, x1, y1, info, pockets):
    lay = ctx.lay
    T = "A-ANNO-TTLB"
    fid = f["id"]
    pad = 3.0
    xa, wa = x0 + pad, (x1 - x0) - 2 * pad
    # ---- content first, so the text scale u can be chosen to fill the column
    srows = []
    for s in lay["streams"]:
        if s["span"][0] <= fi <= s["span"][1]:
            role = []
            if s.get("source") == fi and s["kind"] != "raw":
                role.append("made here")
            use = s.get("perFloor", {}).get(fid)
            if use and not (s["kind"] == "product" and fi == 0 and s.get("source", 0) != 0):
                role.append(f"use {fmt(use)}" if s["kind"] != "product" else f"out {fmt(use)}")
            role += stream_route(s, fi, ctx.lift_cpl)
            if s.get("auto"):
                ids_ = sorted(b["id"] for b in f["belts"] + f["pipes"] if b.get("stream") == s["id"])
                role = [id_list(ids_) if len(ids_) <= 4 else f"{len(ids_)} {'pipes' if s.get('kind') == 'fluid' else 'belts'}: {ids_[0]} … {ids_[-1]}"]
            srows.append([ctx.scol[s["id"]], s["id"], s["item"], fmt(s["rate"]), s["tier"], ", ".join(role)])
    erows = []
    for item in f["steps"]:
        ms = [m for m in f["machines"] if m["item"] == item]
        if not ms:
            continue
        s = ctx.steps.get(item, {})
        tags = [m["tag"] for m in ms]
        erows.append([f"{tags[0]}..{tags[-1]}" if len(tags) > 1 else tags[0], s.get("machine", ms[0]["machine"]), item, s.get("recipe", ""),
                      str(len(ms)), pct(s.get("clock", ms[0].get("clock", 1))), fmt(sum(m["powerMW"] for m in ms))])
    erows.append(["TOTAL", "", "", "", str(len(f["machines"])), "", fmt(sum(m["powerMW"] for m in f["machines"]))])
    fac = ctx.fkind != "production" or not f["steps"]
    ecolors_ = None
    if fac:                                   # facility: group by machine, role and fuel / item; generators show their output
        groups = {}
        for m in f["machines"]:
            role = m.get("role", "process")
            key = (m["machine"], role, m.get("fuel") or m["item"] or "", bool(m.get("handPlaced")))
            groups.setdefault(key, []).append(m)
        erows, ecolors_ = [], []
        prod = cons = 0.0
        for (mach, role, what, hand), ms in groups.items():
            if role in ("extractor", "station", "platform"):
                what = machine_attribs(ctx, ms[0])["ITEM"]
            tags = [m["tag"] for m in ms]
            if role == "generator":
                mw = sum(gen_mw(ctx, m) for m in ms)
                prod += mw
                mws = f"+{fmt(mw)}"
            else:
                mw = sum(m["powerMW"] for m in ms)
                cons += mw
                mws = f"-{fmt(mw)}" if mw else "0"
            clk = Counter(m.get("clock", 1) for m in ms).most_common(1)[0][0] if role in ("generator", "extractor", "process") else None
            erows.append([f"{tags[0]}..{tags[-1]}" if len(tags) > 1 else tags[0], mach + (" (hand)" if hand else ""), role, what, str(len(ms)),
                          pct(clk) if clk is not None else "", mws])
            ecolors_.append("#c62828" if hand else None)
        erows.append(["TOTAL", "", "", "", str(len(f["machines"])), "", (f"+{fmt(prod)} / -{fmt(cons)}" if prod else f"-{fmt(cons)}") if cons else (f"+{fmt(prod)}" if prod else "0")])
        ecolors_.append(None)
    xtables = []                               # (title, cols, rows, row colours): storage bays, power balance, ports, hand-placed
    # pipe schedule, ports, hand-placed and hand-routed tables, pipe notes and the fluid legend: on every drawing that has pipes
    # or hand-placed / hand-routed items (a hall with fluids, a plant with a miner on its node), not only on facility drawings
    xt = fac or bool(f["pipes"]) or any(m.get("handPlaced") for m in f["machines"]) or any(b.get("handRouted") for b in f["belts"] + f["pipes"])
    if fac:
        bays = [b for b in ctx.fac.get("storage") or [] if fi == 0 or b.get("floor") == fid]
        if bays and (fi == 0 or any(b.get("floor") == fid for b in bays)):
            xtables.append(("STORAGE BAYS", [("TAG", 24, "L"), ("ITEM", 30, "L"), ("CONT.", 12, "R"), ("SLOTS", 12, "R"), ("CAPACITY", 22, "R"),
                                             ("IN /min", 16, "R"), ("OUT /min", 17, "R"), ("BUFFER", wa - 133, "R")],
                            [[b.get("tag", ""), b.get("item", ""), str(b.get("containers", "")), str(b.get("slots", "")),
                              f"{b['capacityItems']:,}" if b.get('capacityItems') is not None else "", fmt(b.get("inRate", 0)), fmt(b.get("outRate", 0)),
                              f"{fmt(b['bufferMin'])} min" if b.get("bufferMin") is not None else ""] for b in bays], None))
        pw = ctx.fac.get("power") or {}
        if pw and fi == 0:
            ex = pw.get("exportMW", (pw.get("producedMW") or 0) - (pw.get("consumedMW") or 0))
            xtables.append(("POWER BALANCE", [("PRODUCED MW", 40, "R"), ("CONSUMED MW", 40, "R"), ("EXPORT (+) / IMPORT (-) MW", wa - 80, "R")],
                            [[fmt(pw.get("producedMW") or 0), fmt(pw.get("consumedMW") or 0), ("+" if ex > 0 else "") + fmt(ex)]], None))
    if xt:
        if f["pipes"]:
            pg = defaultdict(list)
            for p_ in f["pipes"]:
                pg[(p_.get("kind", ""), p_.get("fluid", ""), p_.get("rate", 0), p_.get("tier", ""))].append(p_)
            prows, pcols = [], []
            for key_ in sorted(pg, key=lambda k_: pg[k_][0]["id"]):
                grp = pg[key_]
                ln3 = sum(math.dist(a[:3] + [0.0] * (3 - len(a[:3])), b[:3] + [0.0] * (3 - len(b[:3]))) for q in grp for a, b in zip(q["points"], q["points"][1:]))
                cap = PIPE_CAP.get(key_[3])
                prows.append([grp[0]["id"] if len(grp) == 1 else f"{grp[0]['id']} … {grp[-1]['id']}", key_[0], key_[1], fmt(key_[2]), key_[3] or "",
                              str(len(grp)), fmt(cap) if cap else "", fmt(ln3)])
                pcols.append("#c62828" if cap and key_[2] > cap + 1e-6 else None)
            xtables.append(("PIPE SCHEDULE (m³/min per pipe)", [("PIPE / RANGE", 56, "L"), ("KIND", 16, "L"), ("FLUID", 20, "L"), ("RATE", 14, "R"),
                                                                ("TIER", 11, "L"), ("QTY", 10, "R"), ("CAP.", 13, "R"), ("LEN m", wa - 140, "R")], prows, pcols))
        fports = floor_ports(ctx, fi)
        if fports:
            xtables.append(("PORTS / LINK ATTACHMENTS", [("PORT", 17, "L"), ("DIR", 10, "C"), ("MODE", 14, "L"), ("ITEM", 32, "L"), ("RATE", 25, "R"),
                                                         ("AT x, y, z (m)", 34, "L"), ("LINK", wa - 132, "L")],
                            [[p["id"], p.get("dir", "").upper(), p.get("mode", ""), p.get("item", ""),
                              f"{fmt(p.get('rate', 0))}{rate_unit(p.get('mode'), p.get('item'))}",
                              f"{p['x']:g}, {p['y']:g}, {p.get('z', 0):g}", p.get("link") or ""] for p in fports], None))
        hrows = [[m["tag"], m["machine"], m.get("node") or "", ctx.hand[m["tag"]]] for m in f["machines"] if m["tag"] in ctx.hand]
        if fi == 0:
            hrows += [[hp.get("tag", ""), hp.get("class", "").replace("Build_", "").replace("_C", ""), hp.get("node", ""), hp.get("reason", "")]
                      for hp in ctx.hand_extra]
        if hrows:
            xtables.append(("HAND-PLACED (not in any blueprint)", [("TAG", 18, "L"), ("EQUIPMENT", 34, "L"), ("ON NODE", 44, "L"), ("REASON", wa - 96, "L")],
                            hrows, ["#c62828"] * len(hrows)))
        rrows = [[b["id"], kind_, b.get("item") or b.get("fluid") or "", f"{fmt(b.get('rate', 0))}{' m³' if kind_ == 'pipe' else ''}", b.get("tier") or "",
                  b.get("reason") or b.get("note") or "terrain run"]
                 for kind_, lst in (("belt", f["belts"]), ("pipe", f["pipes"])) for b in lst if b.get("handRouted")]
        if rrows:
            xtables.append(("HAND-ROUTED: ROUTE BY HAND (not in any blueprint)", [("ID", 46, "L"), ("TYPE", 10, "L"), ("ITEM", 24, "L"), ("/min", 16, "R"),
                                                                                  ("TIER", 10, "L"), ("NOTE", wa - 106, "L")], rrows, ["#c62828"] * len(rrows)))
    for t_ in xtables:
        ctx.features.setdefault("tables", {}).setdefault(t_[0].split(" (")[0].split(":")[0], []).append(fid)
    stf = next((s for s in lay.get("stats", {}).get("floors", []) if s["id"] == fid), {})
    wk = f.get("walk", {})
    ok = not wk.get("unreachable")
    ntiles = len([t for t in lay.get("tiles", []) if t["floor"] == fid and t["row"] != "ST"])
    fc = Counter(c["kind"] for c in ctx.cpl if c["floor"] == fid)
    L, W = ctx.L, ctx.W
    data = [("FFL / floor height", f"+{f['ffl']:.3f} m  /  {f['height']:.1f} m  (clear {f['height'] - 1:.1f} m)"),
            ("Header bus level", f"+{f.get('zBus', 0):.1f} m above FFL; lanes from +4.0 m"
                                 + (f"; trunks at +{f['zTrunk']:.1f} m" if f.get("zTrunk") and ctx.has_trunk else "")),
            ("Floor area", f"{L:.0f} × {W:.0f} m = {L * W:,.0f} m²"),
            ("Machines / rows", f"{len(f['machines'])} machines in {len(f['rows'])} rows"),
            ("Utilisation", f"{stf.get('utilisation', 0) * 100:.1f} % of floor area (depth used {stf.get('depthUsedM', f.get('depth', 0)):.1f} m)"),
            ("Power", f"{f.get('powerMW', 0):.1f} MW"),
            ("Walk check", f"{'PASS' if ok else 'FAIL'}: {wk.get('reachable', '?')}/{wk.get('machines', '?')} machines reachable; "
                           f"{wk.get('freeFloorReachedPct', '?')} % free floor reached; max walk {wk.get('maxWalkM', '?')} m"
                           + ("" if ok else "; unreachable: " + ", ".join(wk.get("unreachable", [])))),
            ("Tiles / couplings", f"{ntiles} {ctx.tile_word} ({ctx.tile_desc}) + stair tile; {fc.get('belt', 0)} belt, {fc.get('lift', 0)} lift, "
                                  f"{fc.get('power', 0)} power " + ("couplings" if ctx.designer else "edge crossings"))]
    fmods = []
    for ri in range(len(f["rows"])):
        m = ctx.row_mod.get(f"{fid}-R{ri + 1}")
        if m and m["code"] not in fmods:
            fmods.append(m["code"])
    if fmods:
        data.append(("Row modules", f"{len(fmods)} type(s): " + ", ".join(fmods) + f"  (library: {len(ctx.modules)} on the key plan)"))
    if ctx.cells > 1:
        data.append(("Site", f"TYPICAL CELL × {ctx.cells}: identical cells at x = " + ", ".join(f"{o[0]:.0f}" for o in ctx.cell_offsets) + " m"))
    notes = ["All dimensions in metres; 8 m structural grid. Origin = building SW corner at L1 FFL; X east, Y north.",
             f"Overhead manifold lanes at +4.0 m above FFL, stepping 2.0 m out and 2.0 m up per lane: 3.0 m clear headroom under the lowest lane. "
             f"Header bus at +{f.get('zBus', 0):.1f} m.",
             "Conveyors are drawn dashed (HIDDEN) because they are overhead, above the plan cut plane. Line colour = stream; arrows show flow.",
             "Only machines, conveyor lifts, risers, power poles and walls stand on the floor. Machines yaw 0: inputs on the south face (green), "
             "output on the north face (red).",
             (f"Composite blueprint: floor cut into {ctx.S:.0f} m tiles ({ctx.designer} designer). Each belt crossing a cut has a 2 m gap; "
              "every coupling C-nnn must be stitched after both tiles are placed." if ctx.designer else
              f"No blueprint designer at this tier: build by hand from this plan. The floor is split into {ctx.S:.0f} m sections (key plan) "
              "only to order the work; belts and power run straight through the section edges."),
             "Risers stand in the rack at the south wall and pass through lift floor holes (dashed squares) into the slab above."]
    if ctx.has_trunk:
        notes.append(f"Modular archetype: E-W trunk lines (heavy long-dash) run at +{f.get('zTrunk') or 0:.1f} m in standard slots near the south edge of each "
                     "tile row and feed the local headers; local buses run N-S in each tile column.")
    if fmods:
        notes.append("Row tags MOD-xx name the row module: identical rows are calibrated once in the game and reused (module library on the key plan).")
    if ctx.cells > 1:
        notes.append(f"This sheet shows the TYPICAL CELL. The plant is {ctx.cells} identical cells side by side along X at a {ctx.cell_pitch:.0f} m pitch "
                     "(16 m road between cells); see the site plan on the key plan.")
    if fac:
        roles = Counter(m.get("role", "process") for m in f["machines"])
        nh = sum(1 for m in f["machines"] if m.get("handPlaced"))
        pw = ctx.fac.get("power") or {}
        data = [d for d in data if d[0] not in ("Header bus level", "Machines / rows", "Power", "Tiles / couplings")]
        data.insert(2, ("Equipment", f"{len(f['machines'])} items: " + ", ".join(f"{n} {r}" for r, n in sorted(roles.items())) + (f"; {nh} placed by hand" if nh else "")))
        data.append(("Power", (f"produced {fmt(pw.get('producedMW') or 0)} MW · used {fmt(pw.get('consumedMW') or 0)} MW · export "
                               f"{fmt(pw.get('exportMW', 0))} MW") if pw else f"{f.get('powerMW', 0):.1f} MW"))
        data.append(("Tiles / couplings", f"{ntiles} {ctx.tile_word} ({ctx.tile_desc})" + (" + stair tile" if ctx.has_stair else "")
                     + f"; {fc.get('belt', 0)} belt, {fc.get('lift', 0)} lift, " + (f"{fc['pipe']} pipe, " if fc.get("pipe") else "")
                     + (f"{fc['rail']} rail, " if fc.get("rail") else "") + f"{fc.get('power', 0)} power "
                     + ("couplings" if ctx.designer else "edge crossings")))
        if ctx.world:
            w_ = ctx.world
            org_ = (ctx.fac.get("origin") or (lay["meta"].get("facility") or {}).get("origin") or {})
            data.append(("World position", f"site X {w_.get('x', 0):,.0f} · Y {w_.get('y', 0):,.0f} · Z {w_.get('z', 0):,.0f} m, yaw {w_.get('yaw', 0)}°"
                         + (f"; slab SW corner (local 0, 0) at X {org_['worldX']:,.1f} · Y {org_['worldY']:,.1f}" if "worldX" in org_ else "")
                         + " (game world Y runs south)"))
        has_pipe, pipes_ = bool(f["pipes"]), f["pipes"]
        notes = [notes[0], "Conveyors are drawn dashed (HIDDEN): they are overhead, above the plan cut plane. Line colour = item; arrows show flow; "
                           "labels give belt id, item, rate and tier."]
        if has_pipe:
            notes.append("Pipes are drawn continuous on P-PIPE-WATR / P-PIPE-FUEL / P-PIPE-PROC (colour = fluid) with id, fluid, rate and tier; "
                         "Mk1 carries 300 and Mk2 600 m³/min. A pump (PU) is needed within every 20 m (Mk1) or 50 m (Mk2) of rise.")
        if ctx.hand:
            notes.append("Red dashed outlines tagged PLACE BY HAND are not in any blueprint (miners, extractors): build them by hand first, "
                         + ("then place the tiles" if ctx.designer else "then build the rest") + " (HAND-PLACED schedule).")
        if ctx.ports:
            notes.append("Ports P-xx mark where master-plan links attach (mode, rate, link id). A belt or pipe of kind handoff ends at a port; "
                         "the link continues it outside the facility.")
        gens = [m for m in f["machines"] if m.get("role") == "generator"]
        if ctx.fkind == "power" or gens:
            fuels = ", ".join(sorted({m.get("fuel") or m["item"] for m in gens if m.get("fuel") or m["item"]})) or "fuel"
            notes.append(f"Power plant: {len(gens)} generator(s) on {fuels}. Every generator needs its fuel feed"
                         + (" and its water feed" if has_pipe else "") + "; export = produced - own use (POWER BALANCE).")
        if ctx.fkind == "storage" or any(m.get("role") in ("station", "platform") for m in f["machines"]):
            notes.append(("Storage hub: bays hold the buffer minutes in STORAGE BAYS (capacity / out rate). " if ctx.fkind == "storage" else "")
                         + "The heavy bar on a station marks its dock side, which must face its rail or road."
                         + (" Train stations and freight platforms need the Mk2 designer or later." if ctx.designer else ""))
        if ctx.fkind == "outpost":
            notes.append("Outpost: miners stand on the world nodes listed under HAND-PLACED; the collector belts, power and outbound dock "
                         + ("are in the blueprint tiles." if ctx.designer else "are built by hand from this plan."))
        if any(b.get("handRouted") for b in f["belts"] + f["pipes"]):
            notes.append("ROUTE BY HAND: belts (phantom line) and pipes (dashed) that follow the terrain are not in any blueprint; build them on site "
                         + ("after the tiles" if ctx.designer else "last") + " (HAND-ROUTED schedule).")
        notes.append(f"Composite blueprint: floor cut into {ctx.S:.0f} m tiles ({ctx.designer} designer); hand-placed items are left out of every tile."
                     if ctx.designer else f"No blueprint designer at this tier: build by hand from this plan, {ctx.S:.0f} m section by section "
                     "in key-plan order (#).")
    elif xt:   # a plant drawing with pipes or hand-placed items: the same notes as on a facility drawing
        if f["pipes"]:
            notes.append("Pipes are drawn continuous on P-PIPE-WATR / P-PIPE-FUEL / P-PIPE-PROC (colour = fluid) with id, fluid, rate and tier; "
                         "Mk1 carries 300 and Mk2 600 m³/min (PIPE SCHEDULE). Machine pipe ports are blue rings (a dot for an output).")
        if any(m.get("handPlaced") for m in f["machines"]):
            notes.append("Red dashed outlines tagged PLACE BY HAND are not in any blueprint (miners, extractors): build them by hand first (HAND-PLACED schedule).")
        if any(b.get("handRouted") for b in f["belts"] + f["pipes"]):
            notes.append("ROUTE BY HAND: belts (phantom line) and pipes (dashed) that follow the terrain are not in any blueprint; build them on site (HAND-ROUTED schedule).")
    mn = mirror_note(ctx, f) if fi == 0 else None
    if mn:
        notes.append(mn)
        ctx.features["mirrorNote"] = mn
    issues = [s for s in lay.get("issues", []) if s.startswith(fid + " ") or f" {fid} " in s or f"({fid})" in s or f"on {fid}" in s]
    if pockets:
        issues.append(f"Walk grid: {sum(p['area'] for p in pockets):.0f} m² of free floor in {len(pockets)} pocket(s) is not reachable (red hatch).")
    allnotes = notes + [f"ISSUE: {s}" for s in issues] + [f"WARNING{' ' + t if t else ''} ({g.split(':')[0]}): {g.split(': ', 1)[-1]}"
                                                           + (" (amber ring on the plan)" if t else "") for t, _, _, g in (ctx.gwarn if fi == 0 else [])]
    items = legend_items(ctx.has_trunk, legend_features(ctx, f, fi) if fac else None, legend_features(ctx, f, fi) if xt and not fac else None)
    if not ctx.designer:
        items = [(NO_DESIGNER_LEGEND.get(lab, lab),) + tuple(rest) for lab, *rest in items]
    nrow = math.ceil(len(items) / 2)
    TB_H = 68
    key_h = 47 if ctx.nF > 1 or not fac else 36

    def need(u):
        hh = key_h + 9 + nrow * 5.0 * u + 2
        hh += 1.5 + 5.2 + (len(srows) + 1) * 4.0 * u + 2.5
        hh += 1.5 + 5.2 + (len(erows) + 1) * 4.0 * u + 2.5
        hh += sum(1.5 + 5.2 + (len(t[2]) + 1) * 4.0 * u + 2.5 for t in xtables)
        hh += 7 + sum(len(wrap(v, wa - 34 * u, 2.0 * u, "GA-NARROW")) for _, v in data) * 3.7 * u + 1.5
        hh += 7 + sum(len(wrap(n, wa - 6, 2.0 * u, "GA-NARROW")) * 3.3 * u + 0.6 for n in allnotes)
        return hh + TB_H + 3

    u = next((u for u in (1.3, 1.25, 1.2, 1.15, 1.1, 1.05, 1.0, 0.95, 0.9, 0.85, 0.8) if need(u) <= (y1 - y0)), 0.75)

    sh.line(x0, y0, x0, y1, T, lw=50)
    y = y1
    # -- key: floor stack + north arrow
    floors = lay["floors"]
    if key_h < 47:
        sh.text("KEY — SITE", xa, y - 4, 2.8, "A-ANNO-SYMB", "ML", "GA-BOLD")
        w_ = ctx.world or {}
        lines_ = [("SITE", f"{ctx.fid or lay['meta'].get('title', '')}  ({ctx.fkind})"),
                  ("WORLD", f"X {w_.get('x', 0):,.0f} · Y {w_.get('y', 0):,.0f} · Z {w_.get('z', 0):,.0f} m" if w_ else "not given"),
                  ("LINKS", ", ".join(sorted({p["link"] for p in ctx.ports if p.get("link")})) or "none"),
                  ("FLOORS", f"{ctx.nF} (L1 FFL +{floors[0]['ffl']:.0f}, roof +{lay['building']['height']:.0f} m)")]
        for i, (kk, v) in enumerate(lines_):
            sh.text(kk, xa, y - 10.5 - i * 5.2, 2.2, "A-ANNO-SYMB", "ML", "GA-NBOLD")
            sh.text(v, xa + 17, y - 10.5 - i * 5.2, 2.2, "A-ANNO-SYMB", "ML", "GA-NARROW", wmax=wa - 17 - 44)
    else:
        sh.text("KEY — FLOOR STACK", xa, y - 4, 2.8, "A-ANNO-SYMB", "ML", "GA-BOLD")
        roof = lay["building"].get("height", floors[-1]["ffl"] + floors[-1]["height"])
        kh, kw_ = 34.0, 66.0
        kz = kh / max(roof, 1)
        kx0, ky0 = xa + 18, y - 8 - kh
        if ctx.has_stair:
            sh.fill(kx0 - 5, ky0, kx0 - 0.8, ky0 + roof * kz, "A-ANNO-SYMB", "#ece6f5")
            sh.rect(kx0 - 5, ky0, kx0 - 0.8, ky0 + roof * kz, "A-ANNO-SYMB", lw=13)
            sh.text("STAIR", kx0 - 2.9, ky0 + roof * kz * 0.5, 1.7, "A-ANNO-SYMB", "MC", "GA-NARROW", rot=90)
        for i, fl in enumerate(floors):
            za, zb = ky0 + fl["ffl"] * kz, ky0 + (fl["ffl"] + fl["height"]) * kz
            if i == fi:
                sh.fill(kx0, za, kx0 + kw_, zb, "A-ANNO-SYMB", tint(FLOOR_COL[i % len(FLOOR_COL)], 0.35))
            sh.rect(kx0, za, kx0 + kw_, zb, "A-ANNO-SYMB", lw=35 if i == fi else 18)
            sh.text(f"{fl['id']}", kx0 - 7, (za + zb) / 2, 2.4, "A-ANNO-SYMB", "MR", "GA-BOLD" if i == fi else "GA-TEXT")
            sh.text(f"+{fl['ffl']:.0f}", kx0 + kw_ + 2, za + 1.2, 1.9, "A-ANNO-SYMB", "ML", "GA-NARROW")
            sh.text(fl["name"] + ("  ◄ THIS SHEET" if i == fi else ""), kx0 + 2, (za + zb) / 2, min(2.0, (zb - za) * 0.45), "A-ANNO-SYMB", "ML",
                    "GA-NBOLD" if i == fi else "GA-NARROW", wmax=kw_ - 4)
        sh.text(f"RF +{roof:.0f}", kx0 + kw_ + 2, ky0 + roof * kz, 1.9, "A-ANNO-SYMB", "ML", "GA-NARROW")
    nx, ny, nr = x1 - pad - 19, y - 24, 11
    sh.cv.circle(sh.P(nx, ny), nr * sh.k, "A-ANNO-SYMB", lw=25)
    sh.cv.solid([sh.P(nx, ny + nr - 1), sh.P(nx - 4.5, ny - nr + 3), sh.P(nx, ny - nr + 6.5)], "A-ANNO-SYMB", 7)
    sh.pline([(nx, ny + nr - 1), (nx + 4.5, ny - nr + 3), (nx, ny - nr + 6.5)], "A-ANNO-SYMB", closed=True, lw=25)
    sh.text("N", nx, ny + nr + 3.2, 4.0, "A-ANNO-SYMB", "MC", "GA-BOLD")
    sh.text("PLAN NORTH = +Y", nx, ny - nr - 3.0, 1.9, "A-ANNO-SYMB", "MC", "GA-NARROW")
    y = y - key_h
    sh.line(x0, y, x1, y, T, lw=25)

    # -- legend
    y -= 1.5
    sh.text("LEGEND", xa, y - 2.6, 2.8, "A-ANNO-LEGN", "ML", "GA-BOLD")
    y -= 5.5
    k = sh.k
    colw = wa / 2
    rh = 5.0 * u
    for i, (label, fn) in enumerate(items):
        cx = xa + (i // nrow) * colw
        cy = y - (i % nrow) * rh - rh / 2
        fn(sh, cx + 1, cy, 13.0, k)
        sh.text(label, cx + 16, cy, 2.0 * u, "A-ANNO-LEGN", "ML", "GA-NARROW", wmax=colw - 17)
    y -= nrow * rh + 2
    sh.line(x0, y, x1, y, T, lw=25)

    # -- streams, equipment
    y = table(sh, xa, y - 1.5, [("", 7, "C"), ("ID", 13, "L"), ("ITEM", 34, "L"), ("/min", 13, "R"), ("TIER", 10, "C"), ("ON THIS FLOOR", wa - 77, "L")],
              srows, title="STREAMS ON THIS FLOOR (line colour)", h=2.1 * u, rh=4.0 * u, swatch=True) - 2.5
    sh.line(x0, y, x1, y, T, lw=25)
    if fac:
        y = table(sh, xa, y - 1.5, [("TAG RANGE", 25, "L"), ("EQUIPMENT", 44, "L"), ("ROLE", 18, "L"), ("FUEL / ITEM", 28, "L"), ("QTY", 10, "R"),
                                    ("CLOCK", 13, "R"), ("MW", wa - 138, "R")], erows,
                  title="EQUIPMENT SCHEDULE" + ("  (red = place by hand)" if any(ecolors_) else ""), h=2.1 * u, rh=4.0 * u, row_colors=ecolors_) - 2.5
    else:
        y = table(sh, xa, y - 1.5, [("TAG RANGE", 25, "L"), ("EQUIPMENT", 22, "L"), ("PRODUCT", 33, "L"), ("RECIPE", 33, "L"), ("QTY", 10, "R"),
                                    ("CLOCK", 13, "R"), ("MW", wa - 136, "R")], erows, title="EQUIPMENT SCHEDULE", h=2.1 * u, rh=4.0 * u) - 2.5
    sh.line(x0, y, x1, y, T, lw=25)
    for title_, cols_, rows_, rc_ in xtables:
        y = table(sh, xa, y - 1.5, cols_, rows_, title=title_, h=2.1 * u, rh=4.0 * u, row_colors=rc_) - 2.5
        sh.line(x0, y, x1, y, T, lw=25)

    # -- floor data
    sh.text("FLOOR DATA", xa, y - 4.1, 2.8, "A-ANNO-SCHD", "ML", "GA-BOLD")
    y -= 7.0
    for kk, v in data:
        sh.text(kk, xa, y - 1.8 * u, 2.0 * u, "A-ANNO-SCHD", "ML", "GA-NBOLD")
        col = None if kk != "Walk check" else ("#2e7d32" if ok else "#c62828")
        for ln in wrap(v, wa - 34 * u, 2.0 * u, "GA-NARROW"):
            sh.text(ln, xa + 33 * u, y - 1.8 * u, 2.0 * u, "A-ANNO-SCHD", "ML", "GA-NARROW", color=col)
            y -= 3.7 * u
    y -= 1.5
    sh.line(x0, y, x1, y, T, lw=25)

    # -- notes
    sh.text("NOTES", xa, y - 4.1, 2.8, "A-ANNO-NOTE", "ML", "GA-BOLD")
    y -= 7.0
    tb_top = y0 + TB_H
    for i, n in enumerate(allnotes):
        col = None if i < len(notes) else "#c62828" if n.startswith("ISSUE") else LAYERS["G-ANNO-WARN"][0]
        lines = wrap(n, wa - 6, 2.0 * u, "GA-NARROW")
        if y - 3.3 * u * len(lines) < tb_top + 1:
            break
        sh.text(f"{i + 1}.", xa, y - 1.8 * u, 2.0 * u, "A-ANNO-NOTE", "ML", "GA-NBOLD", color=col)
        for ln in lines:
            sh.text(ln, xa + 5, y - 1.8 * u, 2.0 * u, "A-ANNO-NOTE", "ML", "GA-NARROW", color=col)
            y -= 3.3 * u
        y -= 0.6
    title_block(sh, x0, y0, x1 - x0, info)


def mirror_note(ctx, f):
    """The placement note for blueprints with items placed at world positions. tile-bp.mjs writes model Y onto Unreal +Y, which
    points south in the game (tile-bp.mjs, frames), so the built block is the N-S mirror of the drawing about each tile centre;
    hand-placed items stand at their world positions as drawn. Says which way the water side faces and which intake ports move."""
    if not ctx.designer:
        return None
    hand = {m["tag"]: m for m in f["machines"] if m.get("handPlaced")}
    ports = [p_ for p_ in ctx.ports if p_.get("dir") == "in" and p_.get("via") in ("node", "water")]
    if not hand and not ports:
        return None
    W = ctx.W
    side = lambda yy: "north" if yy > W / 2 else "south"  # noqa: E731
    parts = []
    runs = {b["id"]: b for b in f["belts"] + f["pipes"] if b.get("handRouted")}
    wp = next((p_ for p_ in ports if p_.get("via") == "water"), None)
    wx = next((m for m in hand.values() if "WaterPump" in m.get("class", "")), None)
    if wp and wx:
        built, river = side(W - wp["y"]), side(wx["y"])
        parts.append(f"placed at yaw 0 (intake end {((ctx.fac.get('block') or {}).get('intakeEnd') or 'as drawn')}), the water side ({wp['id']}, built on the {built} edge) "
                     + (f"faces the river at {wx['tag']} ({river})" if built == river else f"faces away from the river at {wx['tag']} ({river}): route the water main round the slab"))
    for p_ in ports:
        src = next((m for m in hand.values() if p_.get("node") and m.get("node") == p_["node"]), None) if p_.get("via") == "node" else None
        if not src:
            continue
        d_drawn, d_built = abs(src["y"] - p_["y"]), abs(src["y"] - (W - p_["y"]))
        if d_built > d_drawn + 4:
            hr = next((r for r in runs.values() if (r.get("to") or {}).get("port") == p_["id"]), None)
            parts.append(f"{p_['id']} is built on the {side(W - p_['y'])} edge, about {d_built:.0f} m from {src['tag']} (drawn {d_drawn:.0f} m): "
                         f"extend {hr['id'] if hr else 'the hand-off belt'} by hand across the slab end")
    return ("BLUEPRINT ORIENTATION: tile-bp writes model Y onto Unreal +Y, which points south in the game, so the built block is the N-S mirror "
            "of this drawing (about each tile centre); hand-placed items stand at their world positions as drawn. "
            + ("; ".join(parts)[:1].upper() + "; ".join(parts)[1:] + "." if parts else "Place every tile at yaw 0 at its originBuildingM (manifest.json)."))


def legend_features(ctx, f, fi):
    """Which facility symbols appear on this floor (the facility legend lists only those)."""
    fl = {p_.get("fluid") for p_ in f["pipes"]}
    return {"water": "Water" in fl, "fuel": any(x in FUELS for x in fl), "proc": any(x and x != "Water" and x not in FUELS for x in fl),
            "nodes": {n.get("kind") for n in f["fluidNodes"]}, "rail": bool(f["rails"]), "dock": any(m.get("dock") for m in f["machines"]),
            "port": bool(floor_ports(ctx, fi)), "hand": any(m.get("handPlaced") for m in f["machines"]), "belt": bool(f["belts"]),
            "split": bool(f["nodes"]), "lift": bool(f["lifts"]), "zone": bool(f["zones"]), "cpl": any(c["floor"] == f["id"] for c in ctx.cpl),
            "door": any(w.get("kind") == "door" for w in f["walls"]) or bool(f.get("door")),
            "glaz": any(w.get("kind") == "window" for w in f["walls"]),
            "hroute": any(b.get("handRouted") for b in f["belts"] + f["pipes"]), "gwarn": fi == 0 and any(t for t, _, _, _ in ctx.gwarn),
            "pport": any(m.get("pipeIn") or m.get("pipeOut") for m in f["machines"])}


NO_DESIGNER_LEGEND = {"Tile cut line (blueprint tile)": "Section edge (build order; no designer)",
                      "Tile coupling C-nnn (stitch)": "Edge crossing C-nnn (build straight through)"}


def legend_items(trunk=False, fac=None, extra=None):
    def wall(sh, x, y, w, k):
        sh.fill(x, y - 1.0, x + w, y + 1.0, "A-WALL", "#9c9c9c")
        sh.rect(x, y - 1.0, x + w, y + 1.0, "A-WALL")

    def glaz(sh, x, y, w, k):
        wall(sh, x, y, w, k)
        sh.line(x + 1, y, x + w - 1, y, "A-GLAZ", lw=30)

    def door(sh, x, y, w, k):
        sh.line(x, y - 1.6, x, y + 1.6, "A-WALL")
        sh.line(x + 0.5, y - 1.6, x + 0.5 + 3.2, y + 1.6, "A-DOOR", lw=35)
        sh.cv.arc(sh.P(x + 0.5, y - 1.6), 4.5 * k, 0, 45, "A-DOOR", lw=13)
        sh.line(x + w, y - 1.6, x + w, y + 1.6, "A-WALL")

    def opening(sh, x, y, w, k):
        sh.fill(x, y - 1.0, x + 4, y + 1.0, "A-WALL", "#9c9c9c")
        sh.fill(x + w - 4, y - 1.0, x + w, y + 1.0, "A-WALL", "#9c9c9c")
        sh.line(x + 4, y - 1.0, x + w - 4, y - 1.0, "A-WALL", lt="HIDDEN", lw=18)
        sh.line(x + 4, y + 1.0, x + w - 4, y + 1.0, "A-WALL", lt="HIDDEN", lw=18)

    def column(sh, x, y, w, k):
        sh.fill(x + w / 2 - 1.2, y - 1.2, x + w / 2 + 1.2, y + 1.2, "A-COLS", 7)

    def grid(sh, x, y, w, k):
        sh.line(x, y, x + w - 4, y, "S-GRID")
        sh.cv.circle(sh.P(x + w - 2, y), 2 * k, "S-GRID", lt="Continuous")

    def trunkline(sh, x, y, w, k):
        sh.line(x, y, x + w, y, "M-CONV-OVHD", color=STREAM_PAL[2], lw=70, lt="DASHED")
        sh.cv.arrow(sh.P(x + w, y), (1, 0), 2.4 * k, "M-CONV-OVHD", STREAM_PAL[2])

    def belt(sh, x, y, w, k):
        sh.line(x, y, x + w, y, "M-CONV-OVHD", color=STREAM_PAL[0], lw=50)
        sh.cv.arrow(sh.P(x + w, y), (1, 0), 2.4 * k, "M-CONV-OVHD", STREAM_PAL[0])

    def blk(name, layer, sz):
        def fn(sh, x, y, w, k):
            sh.cv.msp.add_blockref(name, sh.P(x + w / 2, y), dxfattribs={**sh.cv.at(layer, color=STREAM_PAL[1]), "xscale": 3.6 * k / sz, "yscale": 3.6 * k / sz})
        return fn

    def riser(sh, x, y, w, k):
        blk("RISER", "M-CONV-RISR", LIFT)(sh, x - 2, y, w, k)
        sh.cv.solid([sh.P(x + w / 2 + 2.5, y - 1.4), sh.P(x + w / 2 + 5, y - 1.4), sh.P(x + w / 2 + 3.75, y + 1.4)], "M-CONV-RISR", STREAM_PAL[1])

    def hole(sh, x, y, w, k):
        sh.rect(x + w / 2 - 2.2, y - 2.2, x + w / 2 + 2.2, y + 2.2, "M-CONV-RISR", color=STREAM_PAL[1], lt="HIDDEN", lw=18)

    def machine(sh, x, y, w, k):
        sh.fill(x + 2, y - 2, x + w - 2, y + 2, "M-EQPM", tint("#4a7fb5", 0.74))
        sh.rect(x + 2, y - 2, x + w - 2, y + 2, "M-EQPM")
        sh.cv.solid([sh.P(x + w / 2 - 1, y - 2), sh.P(x + w / 2 + 1, y - 2), sh.P(x + w / 2, y - 0.6)], "M-EQPM", "#2e7d32")
        sh.cv.solid([sh.P(x + w / 2 - 1, y + 0.6), sh.P(x + w / 2 + 1, y + 0.6), sh.P(x + w / 2, y + 2)], "M-EQPM", "#c62828")

    def pport(sh, x, y, w, k):
        sh.fill(x + 2, y - 2, x + w - 2, y + 2, "M-EQPM", tint("#4a7fb5", 0.74))
        sh.rect(x + 2, y - 2, x + w - 2, y + 2, "M-EQPM")
        sh.cv.circle(sh.P(x + w / 2 - 2.5, y - 1.0), 0.9 * k, "M-EQPM", color="#1565c0", lw=35)
        sh.cv.circle(sh.P(x + w / 2 + 2.5, y + 1.0), 0.9 * k, "M-EQPM", color="#1565c0", lw=35)
        sh.cv.circle(sh.P(x + w / 2 + 2.5, y + 1.0), 0.35 * k, "M-EQPM", color="#1565c0", lw=50)

    def pole(sh, x, y, w, k):
        sh.line(x + 2, y, x + w, y, "E-POWR", lw=13)
        sh.cv.msp.add_blockref("POWER-POLE", sh.P(x + 2, y), dxfattribs={**sh.cv.at("E-POWR"), "xscale": 1.5 * k / POLE_R / 2, "yscale": 1.5 * k / POLE_R / 2})

    def tile(sh, x, y, w, k):
        sh.line(x, y, x + w, y, "X-TILE")

    def cpl(sh, x, y, w, k):
        sh.line(x, y, x + w, y, "M-CONV-OVHD", color=STREAM_PAL[0], lw=35)
        sh.line(x + w / 2, y - 2.2, x + w / 2, y + 2.2, "X-TILE", lw=25)
        sh.cv.msp.add_blockref("COUPLING", sh.P(x + w / 2, y), dxfattribs={**sh.cv.at("X-CPLG", color="#e65100"), "xscale": 2.0 * k / 0.9, "yscale": 2.0 * k / 0.9})

    def zone(kind):
        def fn(sh, x, y, w, k):
            sh.fill(x, y - 1.8, x + w, y + 1.8, "A-AREA-ZONE", ZONE_COL[kind])
            sh.rect(x, y - 1.8, x + w, y + 1.8, "A-AREA-ZONE", color="#8fb98a" if kind == "process" else "#b0b0b0", lw=13)
        return fn

    def walk(sh, x, y, w, k):
        sh.cv.circle(sh.P(x + 2, y), 1.4 * k, "A-WALK", lw=35)
        sh.cv.arrow(sh.P(x + 6, y), (1, 0), 2 * k, "A-WALK", "#2e9e44")
        sh.fill(x + 8, y - 1.8, x + w, y + 1.8, "A-WALK", "#f4b4b4")

    if fac is not None or extra is not None:
        def pipe(layer):
            def fn(sh, x, y, w, k):
                col = LAYERS[layer][0]
                sh.pline([(x, y), (x + w, y)], layer, color=tint(col, 0.62), lw=13, const_width=2.0 * k)
                sh.line(x, y, x + w, y, layer, color=col, lw=25)
                sh.cv.arrow(sh.P(x + w * 0.7, y), (1, 0), 2.2 * k, layer, col)
            return fn

        def fnode(name, sc):
            def fn(sh, x, y, w, k):
                sh.line(x, y, x + w, y, "P-PIPE-WATR", lw=25)
                sh.cv.msp.add_blockref(name, sh.P(x + w / 2, y), dxfattribs={**sh.cv.at("P-PIPE-EQPM", color=LAYERS["P-PIPE-WATR"][0]),
                                                                              "xscale": sc * k, "yscale": sc * k})
            return fn

        def rail(sh, x, y, w, k):
            for o in (-0.9, 0.9):
                sh.line(x, y + o, x + w, y + o, "C-RAIL-TRAK", lw=35)
            for i in range(7):
                sh.line(x + 1 + i * (w - 2) / 6, y - 1.7, x + 1 + i * (w - 2) / 6, y + 1.7, "C-RAIL-TRAK", color="#9e9e9e", lw=13)

        def dock(sh, x, y, w, k):
            sh.fill(x + 2, y - 1.0, x + w - 2, y + 2, "M-EQPM", tint(ROLE_COL["station"], 0.74))
            sh.rect(x + 2, y - 1.0, x + w - 2, y + 2, "M-EQPM")
            sh.line(x + 3, y - 1.9, x + w - 3, y - 1.9, "X-PORT", color=MODE_COL["truck"], lw=100)

        def port(sh, x, y, w, k):
            sh.line(x + 4, y, x + w - 3, y, "X-PORT", color=MODE_COL["belt"], lw=50)
            sh.cv.circle(sh.P(x + 2.5, y), 1.3 * k, "X-PORT", color=MODE_COL["belt"], lw=35)
            sh.cv.arrow(sh.P(x + w, y), (1, 0), 2.6 * k, "X-PORT", MODE_COL["belt"])

        def hroute(sh, x, y, w, k):
            sh.line(x, y + 1.0, x + w, y + 1.0, "M-CONV-HAND", color=STREAM_PAL[0], lw=50, lt="PHANTOM")
            sh.line(x, y - 1.0, x + w, y - 1.0, "P-PIPE-HAND", color=LAYERS["P-PIPE-WATR"][0], lw=35, lt="DASHED")

        def gwarn(sh, x, y, w, k):
            sh.cv.circle(sh.P(x + 3, y), 2.0 * k, "G-ANNO-WARN", lw=50)
            sh.text("W1", x + 6.5, y, 2.0, "G-ANNO-WARN", "ML", "GA-BOLD", color=LAYERS["G-ANNO-WARN"][0])

        def hand(sh, x, y, w, k):
            sh.fill(x + 2, y - 2, x + w - 2, y + 2, "M-EQPM-HAND", tint(ROLE_COL["extractor"], 0.9))
            sh.rect(x + 2, y - 2, x + w - 2, y + 2, "M-EQPM-HAND", color="#c62828", lt="DASHED")

        def fluid_legend(ft):   # the pipe, pipe-port and hand entries (also added to a plant legend)
            out_ = [("Hand-placed: PLACE BY HAND (dashed)", hand)] if ft.get("hand") else []
            out_ += [("ROUTE BY HAND: belt (phantom), pipe (dashed)", hroute)] if ft.get("hroute") else []
            out_ += [("Pipe, water (P-PIPE-WATR)", pipe("P-PIPE-WATR"))] if ft.get("water") else []
            out_ += [("Pipe, fuel / oil (P-PIPE-FUEL)", pipe("P-PIPE-FUEL"))] if ft.get("fuel") else []
            out_ += [("Pipe, other fluid (P-PIPE-PROC)", pipe("P-PIPE-PROC"))] if ft.get("proc") else []
            out_ += [("Machine pipe port: ring in, ring + dot out", pport)] if ft.get("pport") else []
            for kind, label, name, sc in (("junction", "Pipe junction", "FN-JUNCTION", 1.6), ("pump", "Pipeline pump (flow arrow)", "FN-PUMP", 1.5),
                                          ("valve", "Valve", "FN-VALVE", 1.5), ("buffer", "Fluid buffer", "FN-BUFFER", 0.5)):
                if kind in ft.get("nodes", ()):
                    out_.append((label, fnode(name, sc)))
            out_ += [("Port P-xx: link attaches (in / out)", port)] if ft.get("port") else []
            return out_

    if fac is not None:
        out = [("Wall, concrete (cut at floor level)", wall)]
        out += [("Glazing above cut (window tiers)", glaz)] if fac["glaz"] else []
        out += [("Door / gate with swing", door)] if fac["door"] else []
        out += [("Column", column), ("Grid line and bubble", grid), ("Equipment: belt port in (green) / out (red)", machine)]
        out += [("Machine pipe port: ring in, ring + dot out", pport)] if fac.get("pport") else []
        out += [("Hand-placed: PLACE BY HAND (dashed)", hand)] if fac["hand"] else []
        out += [("Overhead conveyor, colour = item", belt)] if fac["belt"] else []
        out += [("ROUTE BY HAND: belt (phantom), pipe (dashed)", hroute)] if fac.get("hroute") else []
        out += [("Gate warning Wn (text in NOTES)", gwarn)] if fac.get("gwarn") else []
        out += [("Splitter / merger (overhead)", blk("NODE-SPLIT", "M-CONV-NODE", NODE))] if fac["split"] else []
        out += [("Conveyor lift at a port", blk("LIFT-DROP", "M-CONV-LIFT", LIFT))] if fac["lift"] else []
        out += [("Pipe, water (P-PIPE-WATR)", pipe("P-PIPE-WATR"))] if fac["water"] else []
        out += [("Pipe, fuel / oil (P-PIPE-FUEL)", pipe("P-PIPE-FUEL"))] if fac["fuel"] else []
        out += [("Pipe, other fluid (P-PIPE-PROC)", pipe("P-PIPE-PROC"))] if fac["proc"] else []
        for kind, label, name, sc in (("junction", "Pipe junction", "FN-JUNCTION", 1.6), ("pump", "Pipeline pump (flow arrow)", "FN-PUMP", 1.5),
                                      ("valve", "Valve", "FN-VALVE", 1.5), ("buffer", "Fluid buffer (8 m)", "FN-BUFFER", 0.5)):
            if kind in fac["nodes"]:
                out.append((label, fnode(name, sc)))
        out += [("Railway track (cut at the break line)", rail)] if fac["rail"] else []
        out += [("Station: heavy bar = dock side", dock)] if fac["dock"] else []
        out += [("Port P-xx: link attaches (in / out)", port)] if fac["port"] else []
        out += [("Power pole and wire", pole), ("Tile cut line (blueprint tile)", tile)]
        out += [("Tile coupling C-nnn (stitch)", cpl)] if fac["cpl"] else []
        out += [("Facility zone", zone("process"))] if fac["zone"] else []
        out += [("Walk start / dead floor", walk)]
        return out
    return [("Wall, concrete (cut at floor level)", wall), ("Glazing above cut (window tiers)", glaz), ("Door / gate with swing", door),
            ("H.L. belt opening (intake / dispatch)", opening), ("Column", column), ("Grid line and bubble", grid),
            ("Overhead conveyor, colour = stream", belt), ("Splitter (overhead)", blk("NODE-SPLIT", "M-CONV-NODE", NODE)),
            ("Merger (overhead)", blk("NODE-MERGE", "M-CONV-NODE", NODE)), ("Drop lift to machine input", blk("LIFT-DROP", "M-CONV-LIFT", LIFT)),
            ("Rise lift from machine output", blk("LIFT-RISE", "M-CONV-LIFT", LIFT)), ("Riser in rack, flow up / down", riser),
            ("Lift floor hole (passthrough)", hole), ("Machine: inputs S, output N", machine), ("Power pole and wire", pole),
            ("Tile cut line (blueprint tile)", tile), ("Tile coupling C-nnn (stitch)", cpl), ("Process zone (row)", zone("process")),
            ("Header zone / core zone", zone("header")), ("Walk start / dead floor", walk)] + (
        [("Trunk line, E-W overhead (modular)", trunkline)] if trunk else []) + (fluid_legend(extra) if extra else [])


# ======================================================================== facilities (base planning, docs/12)
FUELS = {"Fuel", "Turbofuel", "Crude Oil", "Heavy Oil Residue", "Liquid Biofuel", "Rocket Fuel", "Ionized Fuel"}
PIPE_CAP = {"Mk1": 300, "Mk2": 600}
KIND_TITLE = {"power": "POWER PLANT", "storage": "STORAGE HUB", "outpost": "OUTPOST", "station": "STATION", "production": "PLANT", "link": "LINK"}
MODE_COL = {"belt": "#1f77b4", "pipe": "#1565c0", "train": "#5d4037", "truck": "#ef6c00", "drone": "#7b1fa2", "power": "#d49a00"}
FN_PFX = {"junction": "JN", "pump": "PU", "valve": "VL", "buffer": "FB"}
NORMALS = {"W": (-1.0, 0.0), "E": (1.0, 0.0), "S": (0.0, -1.0), "N": (0.0, 1.0)}


def pipe_layer(fluid):
    return "P-PIPE-WATR" if fluid == "Water" else "P-PIPE-FUEL" if fluid in FUELS else "P-PIPE-PROC"


def rate_unit(mode, item=None):
    return " MW" if mode == "power" or item == "Power" else " m³/min" if mode == "pipe" else "/min"


def dedup_xy(points):
    pts = []
    for p in points:
        if not pts or abs(pts[-1][0] - p[0]) > 1e-6 or abs(pts[-1][1] - p[1]) > 1e-6:
            pts.append((p[0], p[1]))
    return pts


def fluid_tags(f):
    """Tags for fluid nodes: their own id / tag, else PU-01, VL-01 ... per floor in file order."""
    n, out = Counter(), []
    for nd in f["fluidNodes"]:
        pf = FN_PFX.get(nd.get("kind"), "FN")
        n[pf] += 1
        out.append(nd.get("id") or nd.get("tag") or f"{pf}-{n[pf]:02d}")
    return out


def pipe_dir_at(f, x, y, names=()):
    """Unit flow direction of the pipe segment through (x, y), preferring the node's own pipes; None when no pipe passes there."""
    best = None
    for p_ in f["pipes"]:
        pts = dedup_xy(p_["points"])
        pri = 0 if p_["id"] in names else 1
        for a, b in zip(pts, pts[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(dx, dy)
            t = max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / ln ** 2))
            d = math.hypot(a[0] + t * dx - x, a[1] + t * dy - y)
            if d < 0.8 and (best is None or (pri, d) < best[0]):
                best = ((pri, d), (dx / ln, dy / ln))
    return best[1] if best else None


def fluid_blocks(doc):
    if "FN-JUNCTION" in doc.blocks:
        return
    a = {"layer": "0", "color": 0}
    b = doc.blocks.new("FN-JUNCTION")
    b.add_circle((0, 0), 1.0, dxfattribs={**a, "lineweight": 25})
    b.add_line((-1.0, 0), (1.0, 0), dxfattribs=a)
    b.add_line((0, -1.0), (0, 1.0), dxfattribs=a)
    b = doc.blocks.new("FN-PUMP")                       # flow along local +x
    b.add_circle((0, 0), 1.1, dxfattribs={**a, "lineweight": 35})
    b.add_solid([(-0.55, -0.65), (-0.55, 0.65), (0.85, 0.0)], dxfattribs=a)
    b = doc.blocks.new("FN-VALVE")                      # bow-tie across the flow, stem and hand wheel
    b.add_lwpolyline([(-1.1, -0.7), (-1.1, 0.7), (1.1, -0.7), (1.1, 0.7)], close=True, dxfattribs={**a, "lineweight": 25})
    b.add_line((0, 0), (0, 1.3), dxfattribs=a)
    b.add_line((-0.55, 1.3), (0.55, 1.3), dxfattribs={**a, "lineweight": 35})
    b = doc.blocks.new("FN-BUFFER")                     # industrial fluid buffer, 8 m diameter
    b.add_circle((0, 0), 4.0, dxfattribs={**a, "lineweight": 35})
    b.add_circle((0, 0), 3.3, dxfattribs={**a, "lineweight": 13})
    b.add_line((-3.3, 0), (3.3, 0), dxfattribs={**a, "lineweight": 13})


def clip_seg(p, q, bx):
    """Liang-Barsky: the part of segment p-q inside box bx, with flags for a clipped start / end; None if outside."""
    x0, y0 = p
    dx, dy = q[0] - x0, q[1] - y0
    t0, t1 = 0.0, 1.0
    for pp, qq in ((-dx, x0 - bx[0]), (dx, bx[2] - x0), (-dy, y0 - bx[1]), (dy, bx[3] - y0)):
        if abs(pp) < 1e-12:
            if qq < 0:
                return None
            continue
        t = qq / pp
        if pp < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
    if t0 > t1 - 1e-9:
        return None
    return (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy), t0 > 1e-9, t1 < 1 - 1e-9


def label_along(cv, texts, pts, h, layer, color, owner, M, style="GA-NARROW", beside=False):
    """Put the first text variant that fits beside one of the straight runs of a polyline (longest run first).
    beside: also try horizontal text next to the middle of each run (for runs shorter than the text)."""
    segs = sorted([(p, q) for p, q in zip(pts, pts[1:]) if math.hypot(q[0] - p[0], q[1] - p[1]) > 1e-6],
                  key=lambda pq: (-round(math.hypot(pq[1][0] - pq[0][0], pq[1][1] - pq[0][1]), 3), pq[0]))
    for ti, s in enumerate(texts):
        w = tw(s, h, style)
        cands = []
        for p, q in segs:
            if abs(q[1] - p[1]) < 1e-6:
                lo, hi, c = min(p[0], q[0]), max(p[0], q[0]), p[1]
                xs = [lo + 0.8 + 0.5 * i for i in range(int(max(0.0, hi - lo - 1.2 - w) / 0.5) + 1)] if hi - lo - 1.2 >= w else []
                xs.sort(key=lambda v: (abs(v + w / 2 - (lo + hi) / 2), v))
                for v in xs[:40]:
                    cands += [(v, c + M(0.7), "BL", 0), (v, c - M(0.7), "TL", 0)]
            elif abs(q[0] - p[0]) < 1e-6:
                lo, hi, c = min(p[1], q[1]), max(p[1], q[1]), p[0]
                ys = [lo + 0.8 + 0.5 * i for i in range(int(max(0.0, hi - lo - 1.2 - w) / 0.5) + 1)] if hi - lo - 1.2 >= w else []
                ys.sort(key=lambda v: (abs(v + w / 2 - (lo + hi) / 2), v))
                for v in ys[:40]:
                    cands += [(c - M(0.7), v, "BL", 90), (c + M(0.7), v, "TL", 90)]
        if beside:
            for p, q in segs:
                mx, my = (p[0] + q[0]) / 2, (p[1] + q[1]) / 2
                if abs(q[0] - p[0]) < 1e-6:
                    cands += [(mx + M(0.9), my, "ML", 0), (mx - M(0.9), my, "MR", 0)]
                else:
                    cands += [(mx, my + M(0.8), "BC", 0), (mx, my - M(0.8), "TC", 0)]
        if cands and cv.place(s, cands, h, layer, style, color, pad=M(0.35), ignore=(owner,), force=False, soft_first=ti == 0):
            return True
    return False


def rail_clip_box(ctx, M):
    sx0 = min(ctx.lay["stair"]["x0"], 0.0)
    return (sx0 - M(4), -M(4), ctx.L + M(4), ctx.W + M(4))


def draw_rails(cv, ctx, f, M):
    """Railway track as two rails with sleepers; track outside the slab is cut at a break line just past the wall."""
    bx = rail_clip_box(ctx, M)
    for r in f["rails"]:
        pts = dedup_xy(r["points"])
        col = "#8d6e63" if r.get("kind") == "approach" else LAYERS["C-RAIL-TRAK"][0]
        for p, q in zip(pts, pts[1:]):
            c = clip_seg(p, q, bx)
            if not c:
                continue
            a, b, cut_a, cut_b = c
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(dx, dy)
            if ln < 1e-6:
                continue
            ux, uy = dx / ln, dy / ln
            nx, ny = -uy, ux
            for o in (-0.75, 0.75):
                cv.line((a[0] + nx * o, a[1] + ny * o), (b[0] + nx * o, b[1] + ny * o), "C-RAIL-TRAK", color=col, lw=35)
            step = max(1.5, M(2.5))
            n = max(1, int(ln / step))
            for i in range(n):
                t = (i + 0.5) * ln / n
                cx, cy = a[0] + ux * t, a[1] + uy * t
                cv.line((cx + nx * 1.4, cy + ny * 1.4), (cx - nx * 1.4, cy - ny * 1.4), "C-RAIL-TRAK", color="#9e9e9e", lw=13)
            for e, cut in ((a, cut_a), (b, cut_b)):
                if cut:   # break line across the track
                    z = [(e[0] + nx * s_ + ux * (0.5 if i % 2 else -0.5), e[1] + ny * s_ + uy * (0.5 if i % 2 else -0.5))
                         for i, s_ in enumerate((-2.2, -1.1, 0.0, 1.1, 2.2))]
                    cv.pline(z, "C-RAIL-TRAK", color="#616161", lw=18)
            cv.reserve((min(a[0], b[0]) - 1.5, min(a[1], b[1]) - 1.5, max(a[0], b[0]) + 1.5, max(a[1], b[1]) + 1.5), hard=False, owner=r["id"])


def port_side(p, L, W):
    d = {"W": abs(p["x"]), "E": abs(L - p["x"]), "S": abs(p["y"]), "N": abs(W - p["y"])}
    s = min(sorted(d), key=lambda k_: d[k_])
    return s if d[s] <= 3.0 else None


def floor_ports(ctx, fi):
    """Ports on floor fi: by their 'floor' id, else by z between this floor's FFL and the next one."""
    floors = ctx.lay["floors"]
    out = []
    for p in ctx.ports:
        if p.get("floor"):
            on = p["floor"] == floors[fi]["id"]
        else:
            z = p.get("z", 0.0) + floors[0]["ffl"]
            on = floors[fi]["ffl"] - 1e-6 <= z < (floors[fi + 1]["ffl"] if fi + 1 < len(floors) else 1e9) or (fi == 0 and z < floors[0]["ffl"])
        if on:
            out.append(p)
    return out


def draw_fluids(cv, ctx, f, M, warnings):
    """Pipes (continuous, AIA plumbing layers, colour = fluid) with flow arrows and riser marks; fluid nodes as blocks."""
    fluid_blocks(cv.doc)
    for p_ in f["pipes"]:
        pts = dedup_xy(p_["points"])
        lyr = pipe_layer(p_.get("fluid"))
        col = LAYERS[lyr][0]
        z = max((pt[2] if len(pt) > 2 else 0.0) for pt in p_["points"])
        cap = PIPE_CAP.get(p_.get("tier"))
        if cap and p_.get("rate", 0) > cap + 1e-6:
            warnings.append(f"pipe {p_['id']}: {fmt(p_['rate'])} m³/min is over the {p_['tier']} capacity of {cap}")
        if len(pts) >= 2 and p_.get("handRouted"):     # routed by hand: dashed centreline only
            cv.pline(pts, "P-PIPE-HAND", color=col, lw=35, lt="DASHED", elevation=z)
        elif len(pts) >= 2:
            cv.pline(pts, lyr, color=tint(col, 0.62), lw=13, const_width=0.9, elevation=z)
            cv.pline(pts, lyr, color=col, lw=25, elevation=z)
            for a, b in zip(pts, pts[1:]):
                cv.reserve((min(a[0], b[0]) - 0.5, min(a[1], b[1]) - 0.5, max(a[0], b[0]) + 0.5, max(a[1], b[1]) + 0.5), hard=False, owner=p_["id"])
            a, b = max(zip(pts, pts[1:]), key=lambda ab: math.hypot(ab[1][0] - ab[0][0], ab[1][1] - ab[0][1]))
            ln = math.hypot(b[0] - a[0], b[1] - a[1])
            if ln > 4:
                d = ((b[0] - a[0]) / ln, (b[1] - a[1]) / ln)
                tip = (a[0] + d[0] * min(ln - 1.0, ln * 0.5 + M(1.2)), a[1] + d[1] * min(ln - 1.0, ln * 0.5 + M(1.2)))
                cv.arrow(tip, d, M(2.2), lyr, col)
        for a, b in zip(p_["points"], p_["points"][1:]):       # vertical runs: riser mark (circle and dot)
            if len(a) > 2 and abs(a[0] - b[0]) < 1e-6 and abs(a[1] - b[1]) < 1e-6 and abs(a[2] - b[2]) > 1e-6:
                cv.circle((a[0], a[1]), 0.8, lyr, color=col, lw=25)
                cv.circle((a[0], a[1]), 0.2, lyr, color=col, lw=50)
                cv.reserve((a[0] - 0.9, a[1] - 0.9, a[0] + 0.9, a[1] + 0.9), hard=False, owner=p_["id"])
    for nd, tag in zip(f["fluidNodes"], fluid_tags(f)):
        kind = nd.get("kind", "junction")
        names = tuple(nd.get("pipes") or ())
        lyr = next((pipe_layer(p_.get("fluid")) for p_ in f["pipes"] if p_["id"] in names), "P-PIPE-WATR")
        d = pipe_dir_at(f, nd["x"], nd["y"], names)
        rot = math.degrees(math.atan2(d[1], d[0])) if d else nd.get("yaw", 0)
        bn = {"pump": "FN-PUMP", "valve": "FN-VALVE", "buffer": "FN-BUFFER"}.get(kind, "FN-JUNCTION")
        cv.msp.add_blockref(bn, (nd["x"], nd["y"]), dxfattribs={**cv.at("P-PIPE-EQPM", color=LAYERS[lyr][0]), "rotation": round(rot, 6) % 360})
        r = 4.1 if kind == "buffer" else 1.4
        cv.reserve((nd["x"] - r, nd["y"] - r, nd["x"] + r, nd["y"] + r), hard=kind == "buffer", owner=tag)


def draw_ports_docks(cv, ctx, f, fi, M):
    """Facility ports (link attachment points: ring at the point, arrow in or out through the wall) and station dock sides."""
    L, W = ctx.L, ctx.W
    for m in f["machines"]:
        d = m.get("dock") or {}
        if not d.get("side") or d["side"] not in NORMALS:
            continue
        hw, hl = m["w"] / 2, m["l"] / 2
        if m.get("yaw", 0) % 180:
            hw, hl = hl, hw
        col = MODE_COL.get(d.get("mode"), "#6a1b9a")
        o = 0.6
        x0, x1, y0, y1 = m["x"] - hw, m["x"] + hw, m["y"] - hl, m["y"] + hl
        seg = {"N": ((x0 + 1, y1 + o), (x1 - 1, y1 + o)), "S": ((x0 + 1, y0 - o), (x1 - 1, y0 - o)),
               "W": ((x0 - o, y0 + 1), (x0 - o, y1 - 1)), "E": ((x1 + o, y0 + 1), (x1 + o, y1 - 1))}[d["side"]]
        cv.line(*seg, "X-PORT", color=col, lw=100)
        cv.reserve((min(seg[0][0], seg[1][0]) - 0.5, min(seg[0][1], seg[1][1]) - 0.5, max(seg[0][0], seg[1][0]) + 0.5, max(seg[0][1], seg[1][1]) + 0.5),
                   hard=False)
    for p in floor_ports(ctx, fi):
        col = MODE_COL.get(p.get("mode"), "#6a1b9a")
        x, y = p["x"], p["y"]
        side = port_side(p, L, W)
        cv.circle((x, y), M(1.3), "X-PORT", color=col, lw=35)
        cv.circle((x, y), M(0.45), "X-PORT", color=col, lw=70)
        cv.reserve((x - M(1.5), y - M(1.5), x + M(1.5), y + M(1.5)))
        if side:
            nx, ny = NORMALS[side]
            a, b = (x + nx * M(1.6), y + ny * M(1.6)), (x + nx * M(6.0), y + ny * M(6.0))
            cv.line(a, b, "X-PORT", color=col, lw=50)
            if p.get("dir") == "out":
                cv.arrow((b[0] + nx * M(1.6), b[1] + ny * M(1.6)), (nx, ny), M(2.6), "X-PORT", col)
            else:
                cv.arrow(a, (-nx, -ny), M(2.6), "X-PORT", col)


def port_label(p):
    mode, item = p.get("mode", "?"), p.get("item", "")
    head = f"{p['id']} {mode.upper()} {'OUT' if p.get('dir') == 'out' else 'IN'}"
    link = f" · {p['link']}" if p.get("link") else ""
    return [f"{head} · {item} {fmt(p.get('rate', 0))}{rate_unit(mode, item)}{link}", f"{head}{link}", p["id"]]


def handoff_link(ctx, fi, b):
    """Link id of the facility port a handoff belt or pipe ends at (within 3 m of either end); None otherwise."""
    if b.get("kind") != "handoff" or not b.get("points"):
        return None
    ends = [b["points"][0], b["points"][-1]]
    best = None
    for p in floor_ports(ctx, fi):
        d = min(math.hypot(p["x"] - e[0], p["y"] - e[1]) for e in ends)
        if d <= 3.0 and p.get("link") and len(p["link"]) <= 12 and " " not in p["link"] and (best is None or d < best[0]):
            best = (d, p["link"])
    return best[1] if best else None


def port_groups(ctx, fi):
    """Ports on floor fi in label groups: same wall side, direction, mode and item, each less than 4 m from the next."""
    L, W = ctx.L, ctx.W
    key = lambda p: (port_side(p, L, W) or "-", p.get("dir", ""), p.get("mode", ""), p.get("item") or "")  # noqa: E731
    along = lambda p: p["y"] if key(p)[0] in ("W", "E") else p["x"]  # noqa: E731
    groups = []
    for p in sorted(floor_ports(ctx, fi), key=lambda p: (key(p), along(p), p["id"])):
        if groups and key(p)[0] != "-" and key(groups[-1][-1]) == key(p) and along(p) - along(groups[-1][-1]) < 4.0 + 1e-6:
            groups[-1].append(p)
        else:
            groups.append([p])
    return groups


def group_label(g):
    """Label variants for a group of ports: common prefix + suffixes (P-OUT-ST-104-D1…D7), mode, direction, item, summed rate, links."""
    ids = [p["id"] for p in g]
    pre = os.path.commonprefix(ids)
    pre = pre[:pre.rfind("-") + 1] if "-" in pre else pre
    suf = [i[len(pre):] for i in ids]
    idt = pre + ("/".join(suf) if len(g) <= 3 else f"{suf[0]}…{suf[-1]}")
    mode, item = g[0].get("mode", "?"), g[0].get("item") or ""
    head = f"{idt} {mode.upper()} {'OUT' if g[0].get('dir') == 'out' else 'IN'} ×{len(g)}"
    links = sorted({p["link"] for p in g if p.get("link")})
    lk = f" · {'/'.join(links)}" if links else ""
    rate = sum(p.get("rate", 0) or 0 for p in g)
    return [f"{head} · {item} {fmt(rate)}{rate_unit(mode, item)}{lk}", f"{head}{lk}", f"{idt} ×{len(g)}"]


def facility_labels(cv, ctx, f, fi, M, warnings):
    """Labels for facility belts (by belt id), pipes, fluid nodes, rails and ports; placed after the machine and lane labels."""
    L, W = ctx.L, ctx.W
    fid = f["id"]
    for g in port_groups(ctx, fi):              # ports first: they sit on the wall where space is scarce
        p = g[0]
        col = MODE_COL.get(p.get("mode"), "#6a1b9a")
        side = port_side(p, L, W)
        x, y = sum(q["x"] for q in g) / len(g), sum(q["y"] for q in g) / len(g)
        h = M(2.0)
        nx, ny = NORMALS.get(side, (0.0, 1.0))
        d9 = M(9.6) if len(g) > 1 else M(9)
        if len(g) > 1 and side:                 # bracket across the grouped port arrows
            a_, b_ = g[0], g[-1]
            bra = [(a_["x"] + nx * M(8.4), a_["y"] + ny * M(8.4)), (b_["x"] + nx * M(8.4), b_["y"] + ny * M(8.4))]
            cv.line(*bra, "X-PORT", color=col, lw=35)
            for q in (a_, b_):
                cv.line((q["x"] + nx * M(7.6), q["y"] + ny * M(7.6)), (q["x"] + nx * M(8.4), q["y"] + ny * M(8.4)), "X-PORT", color=col, lw=35)
            cv.reserve((min(c_[0] for c_ in bra) - M(0.3), min(c_[1] for c_ in bra) - M(0.3), max(c_[0] for c_ in bra) + M(0.3), max(c_[1] for c_ in bra) + M(0.3)),
                       hard=False)
        out_c = {"W": [(x - d9, y, "MR", 0)], "E": [(x + d9, y, "ML", 0)], "S": [(x, y - d9, "TC", 0), (x + M(2), y - d9, "TL", 0), (x, y - d9, "MR", 90)],
                 "N": [(x, y + d9, "BC", 0), (x, y + d9, "ML", 90)]}.get(side, [])
        ins = [(x - nx * M(2.4) + dx_, y - ny * M(2.4) + dy_, al, 0)
               for dx_, dy_, al in ((0, M(2.2), "BL"), (0, -M(2.2), "TL"), (M(2.0), 0, "ML"), (-M(2.0), 0, "MR"),
                                    (0, M(5), "BL"), (0, -M(5), "TL"), (M(2), M(4), "BL"), (M(2), -M(4), "TL"), (-M(2), M(4), "BR"), (-M(2), -M(4), "TR"))]
        if side in ("W", "E"):
            ins = [(x - nx * M(2.4), y + M(2.2), "BL" if side == "W" else "BR", 0), (x - nx * M(2.4), y - M(2.2), "TL" if side == "W" else "TR", 0)] + ins
        if len(g) > 1 and side in ("N", "S"):       # inside, just off the wall, across the grouped ports
            dy_ = -ny * M(3.0)
            ins = [(x, y + dy_, "TC" if side == "N" else "BC", 0), (g[0]["x"] - M(1.5), y + dy_, "TR" if side == "N" else "BR", 0),
                   (g[-1]["x"] + M(1.5), y + dy_, "TL" if side == "N" else "BL", 0)] + ins
        if not side:                                  # a port inside the slab: a ring of candidates around it
            ins += [(x + math.cos(math.radians(a_)) * M(r_), y + math.sin(math.radians(a_)) * M(r_), "ML" if math.cos(math.radians(a_)) > 0.3 else
                     "MR" if math.cos(math.radians(a_)) < -0.3 else "MC", 0) for r_ in (3.0, 5.0, 7.5) for a_ in range(0, 360, 45)]
        cands = out_c + ins
        texts = port_label(p) if len(g) == 1 else group_label(g)
        if not any(cv.place(t, cands, h, "X-PORT", "GA-NBOLD", col, force=False, soft_first=mode) for mode in ("strict", False) for t in texts):
            cv.place(texts[-1], cands, h, "X-PORT", "GA-NBOLD", col)
    for tag_, wx_, wy_, _ in (ctx.gwarn if fi == 0 else []):
        if tag_:
            r_ = M(3.6)
            cv.place(tag_, [(wx_ + r_, wy_ + r_ * 0.5, "BL", 0), (wx_ - r_, wy_ + r_ * 0.5, "BR", 0), (wx_ + r_, wy_ - r_ * 0.5, "TL", 0),
                            (wx_ - r_, wy_ - r_ * 0.5, "TR", 0), (wx_, wy_ + r_ + M(0.5), "BC", 0), (wx_, wy_ - r_ - M(0.5), "TC", 0)],
                     M(2.4), "G-ANNO-WARN", "GA-BOLD", LAYERS["G-ANNO-WARN"][0], ignore=(tag_,))
    nolab = []
    for b in f["belts"]:
        if not ctx.streams.get(b.get("stream"), {}).get("auto") and not b.get("handRouted"):   # layout.py streams: lane / trunk labels
            continue
        pts = dedup_xy(b["points"])
        if sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(pts, pts[1:])) < 5:
            continue
        lk = handoff_link(ctx, fi, b)
        lk_ = f" · {lk}" if lk else ""
        if b.get("handRouted"):
            texts = [f"{b['id']} {b['item']} · {fmt(b['rate'])}/min {b['tier']}{lk_} · ROUTE BY HAND", f"{b['id']}{lk_} · ROUTE BY HAND",
                     f"{b['id']} · BY HAND", "ROUTE BY HAND"]
        else:
            texts = [f"{b['id']} {b['item']} · {fmt(b['rate'])}/min {b['tier']}{lk_}", f"{b['id']} · {fmt(b['rate'])}/min {b['tier']}{lk_}"] + \
                ([f"{b['id']}{lk_}", lk] if lk else [b["id"]])
        lyr_ = "M-CONV-HAND" if b.get("handRouted") else "M-CONV-OVHD"
        if not label_along(cv, texts, pts, M(2.0), lyr_, "#c62828" if b.get("handRouted") else ctx.scol.get(b["stream"]), b["id"], M, beside=True):
            nolab.append(b["id"])
    if nolab:
        warnings.append(f"ga-{fid}: no room for the labels of belts {', '.join(nolab)} (item and rate in the STREAMS table)")
    pgrp = defaultdict(list)          # pipes of one spec (kind, fluid, rate, tier): one TYP. label per group of 3 or more
    for p_ in f["pipes"]:
        pgrp[(p_.get("kind"), p_.get("fluid"), p_.get("rate"), p_.get("tier"), bool(p_.get("handRouted")), handoff_link(ctx, fi, p_))].append(p_)
    unlabelled = []
    for key_ in sorted(pgrp, key=lambda k_: pgrp[k_][0]["id"]):
        grp = pgrp[key_]
        p0 = grp[0]
        lyr = pipe_layer(p0.get("fluid"))
        cap = PIPE_CAP.get(p0.get("tier"))
        over = cap and p0.get("rate", 0) > cap + 1e-6
        rate = f"{fmt(p0.get('rate', 0))} m³/min {p0.get('tier', '')}".strip()
        col = "#c62828" if over or p0.get("handRouted") else LAYERS[lyr][0]
        hr = " · ROUTE BY HAND" if p0.get("handRouted") else ""
        lk = handoff_link(ctx, fi, p0)
        lk_ = f" · {lk}" if lk else ""
        if p0.get("handRouted"):
            lyr = "P-PIPE-HAND"
        if len(grp) >= 3:
            ids = [q["id"] for q in grp]
            pre = os.path.commonprefix(ids)
            name = (pre + "…") if len(pre) >= 4 else f"{len(grp)} pipes"
            texts = [f"TYP. {len(grp)}× {name} {p0.get('fluid', '')} · {rate}{lk_}{hr}", f"TYP. {len(grp)}× · {rate}{lk_}{hr}",
                     f"TYP. {len(grp)}×{hr}" if hr else f"TYP. {len(grp)}×{lk_}"]
            mid = sorted(grp, key=lambda q: (abs(grp.index(q) - (len(grp) - 1) / 2), q["id"]))       # try the middle member first
            if not any(label_along(cv, texts, dedup_xy(q["points"]), M(1.9), lyr, col, q["id"], M, beside=True) for q in mid if len(dedup_xy(q["points"])) >= 2):
                unlabelled.append(f"{len(grp)} × {name}")
            continue
        for p_ in grp:
            pts = dedup_xy(p_["points"])
            texts = [f"{p_['id']} {p_.get('fluid', '')} · {rate}{lk_}{hr}", f"{p_['id']} · {rate}{lk_}{hr}"] + \
                ([f"{p_['id']}{hr}", "ROUTE BY HAND"] if hr else [f"{p_['id']}{lk_}"] + ([lk] if lk else []))
            if len(pts) < 2:
                ok = cv.place(texts[-1], [(pts[0][0] + 1.2, pts[0][1], "ML", 0), (pts[0][0], pts[0][1] + 1.2, "BC", 0)], M(1.8), lyr, "GA-NARROW", col, force=False)
            else:
                ok = label_along(cv, texts, pts, M(1.9), lyr, col, p_["id"], M, beside=True)
            if not ok:
                unlabelled.append(p_["id"])
    if unlabelled:
        warnings.append(f"ga-{fid}: no room for the labels of pipes {', '.join(unlabelled)} (see the PIPE SCHEDULE)")
    for nd, tag in zip(f["fluidNodes"], fluid_tags(f)):
        kind = nd.get("kind", "junction")
        if kind == "junction":
            continue
        x, y = nd["x"], nd["y"]
        r = 4.3 if kind == "buffer" else 1.5
        extra = {"pump": f" {nd.get('tier', '')} PUMP", "valve": " VALVE", "buffer": " BUFFER"}.get(kind, "")
        cands = [(x + r, y + r * 0.4, "BL", 0), (x + r, y - r * 0.4, "TL", 0), (x - r, y + r * 0.4, "BR", 0), (x - r, y - r * 0.4, "TR", 0),
                 (x, y + r + 0.3, "BC", 0), (x, y - r - 0.3, "TC", 0)]
        if not cv.place(f"{tag}{extra}".replace("  ", " "), cands, M(1.8), "P-PIPE-EQPM", "GA-NBOLD", force=False, ignore=(tag,)):
            cv.place(tag, cands, M(1.6), "P-PIPE-EQPM", "GA-NBOLD", ignore=(tag,))
    bx = rail_clip_box(ctx, M)
    for r in f["rails"]:
        pts = []
        for p, q in zip(dedup_xy(r["points"]), dedup_xy(r["points"])[1:]):
            c = clip_seg(p, q, grow(bx, -1.0))
            if c:
                pts += [c[0], c[1]]
        segs = [(pts[i], pts[i + 1]) for i in range(0, len(pts) - 1, 2)]
        texts = [f"{r['id']} {r.get('kind', '').upper()} TRACK", r["id"]]
        placed = False
        for a, b in sorted(segs, key=lambda ab: -math.hypot(ab[1][0] - ab[0][0], ab[1][1] - ab[0][1])):
            if label_along(cv, [t for t in texts], [a, b], M(1.9), "C-RAIL-TRAK", "#4e342e", r["id"], M, "GA-NBOLD"):
                placed = True
                break
        if segs and not placed and sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in segs) > 10:     # short approach stubs stay unlabelled
            warnings.append(f"ga-{fid}: no room for the label of rail {r['id']}")


# ======================================================================== key plan
def site_panel(sh, ctx, cx0, cy1, pw, ph):
    """Small site plan: k identical cells side by side along X with a 16 m road between them."""
    L, W, st = ctx.L, ctx.W, ctx.lay["stair"]
    sx0 = min(st["x0"], 0.0)
    offs = [o[0] for o in ctx.cell_offsets]
    xmin, xmax = min(offs) + sx0 - 4, max(offs) + L + 4
    ymin, ymax = -14.0, W + 4
    need = max((xmax - xmin) / (pw - 8), (ymax - ymin) / (ph - 26))
    sc = next((v for v in SCALES if v / 1000 >= need - 1e-9), SCALES[-1])
    f_ = 1000.0 / sc                                     # paper mm per site metre
    ox = cx0 + (pw - (xmax - xmin) * f_) / 2 - xmin * f_
    oy = cy1 - 12 - (ph - 26 - (ymax - ymin) * f_) / 2 - ymax * f_

    def Q(x, y):
        return ox + x * f_, oy + y * f_

    ty = Q(0, ymax)[1] + 14                     # title block of the inset sits just above the drawing
    sh.text(f"SITE PLAN  ·  TYPICAL CELL × {ctx.cells}", Q(xmin, 0)[0], ty, 3.0, "A-ANNO-TEXT", "ML", "GA-BOLD")
    sh.text(f"{ctx.cells} identical cells, pitch {ctx.cell_pitch:.0f} m, 16 m road between cells  ·  1:{sc}", Q(xmin, 0)[0], ty - 4.5, 2.2, "A-ANNO-TEXT",
            "ML", "GA-NARROW", color="#555555")
    # site road along the south side and between cells
    rx0, rx1 = Q(xmin, 0)[0], Q(xmax, 0)[0]
    sh.fill(rx0, Q(0, -12)[1], rx1, Q(0, -4)[1], "A-AREA-ZONE", "#e0e0e0")
    sh.text("SITE ROAD (intake / dispatch side)", (rx0 + rx1) / 2, Q(0, -8)[1], 1.9, "A-AREA-ZONE", "MC", "GA-NARROW", color="#616161")
    for n, x in enumerate(offs):
        x0, y0 = Q(x, 0)
        x1, y1 = Q(x + L, W)
        sh.fill(x0, y0, x1, y1, "A-AREA-ZONE", tint(FLOOR_COL[0], 0.9 if n else 0.75))
        sh.rect(x0, y0, x1, y1, "A-WALL", lw=50)
        if ctx.has_stair:
            sx_a, sy_a = Q(x + st["x0"], st["y0"])
            sx_b, sy_b = Q(x + st["x1"], st["y1"])
            sh.fill(sx_a, sy_a, sx_b, sy_b, "A-FLOR-STRS", "#bdbdbd")
            sh.rect(sx_a, sy_a, sx_b, sy_b, "A-FLOR-STRS", lw=25)
        sh.text(f"CELL {n + 1}", (x0 + x1) / 2, (y0 + y1) / 2 + 2.2, min(3.0, (x1 - x0) / 6), "A-ANNO-TEXT", "MC", "GA-BOLD")
        sh.text("TYPICAL CELL" if n == 0 else f"= CELL 1, X +{x:.0f} m", (x0 + x1) / 2, (y0 + y1) / 2 - 2.2, min(2.2, (x1 - x0) / 9), "A-ANNO-TEXT", "MC",
                "GA-NARROW", color="#444444")
        if n + 1 < len(offs):                         # road between this cell and the next one
            nx_ = Q(offs[n + 1] + sx0, 0)[0]
            if nx_ - x1 > 0.5:
                sh.fill(x1, y0, nx_, y1, "A-AREA-ZONE", "#e0e0e0")
                xm_ = (x1 + nx_) / 2
                sh.line(xm_, y1 + 0.6, xm_, y1 + 3.0, "A-ANNO-TEXT", lw=13)
                sh.text(f"ROAD {offs[n + 1] - x - L:.0f} m", xm_, y1 + 3.4, 1.9, "A-AREA-ZONE", "BC", "GA-NARROW", color="#424242")
    tot = max(offs) + L - (min(offs) + sx0)
    sh.text(f"overall {tot:.0f} m (incl. stair towers) × {W:.0f} m", rx1, Q(0, -12)[1] - 2.0, 2.0, "A-ANNO-TEXT", "TR", "GA-NARROW", color="#333333")


def keyplan_sheet(ctx, outdir, summary, warnings):
    lay = ctx.lay
    L, W, st = ctx.L, ctx.W, lay["stair"]
    floors = lay["floors"]
    panels = [(f["id"], f["name"], f["ffl"]) for f in floors]
    if ctx.fkind == "production" or any(t["floor"] == "RF" for t in lay.get("tiles", [])):
        panels.append(("RF", "Roof", lay["building"].get("height", 0)))
    if ctx.cells > 1:
        panels.append(("SITE", "Site plan", None))
    tiles = lay.get("tiles", [])
    if ctx.designer:
        notes = ["Offset = tile SW corner from the building origin (SW corner at L1 FFL), metres; Z is the floor FFL.",
                 f"Each tile fits the {ctx.designer} Blueprint Designer cube ({ctx.S:.0f} m). Place in order #"
                 + ("; the stair tile first on each floor." if ctx.has_stair else "."),
                 "Couplings (dots): belts crossing a cut have a 2 m gap; risers pass through lift floor holes; power wires cross tiles."]
    else:
        notes = ["Offset = section SW corner from the building origin (SW corner at L1 FFL), metres; Z is the floor FFL.",
                 "No blueprint designer at this tier: build by hand from this plan. Sections only order the work: build them in order #"
                 + ("; the stair section first on each floor." if ctx.has_stair else "."),
                 f"Sections are {ctx.S:.0f} m" + (" (the Mk1 designer cube), so they can be saved as blueprints once the designer is unlocked."
                                                    if abs(ctx.S - 32) < 0.1 else "."),
                 "Dots: belts, lifts and power crossing a section edge; built by hand they run straight through (no gap)."]
    if ctx.modules:
        notes.append("Module library: rows with the same module code are identical up to translation; calibrate one in the game, then reuse it.")
    if ctx.cells > 1:
        notes.append(f"Offsets are within the TYPICAL CELL. Cell n adds ((n-1) × {ctx.cell_pitch:.0f} m, 0, 0); all {ctx.cells} cells use the same tiles.")
    nl = [(i, ln) for i, n in enumerate(notes) for ln in wrap(n, PANEL_W - 12, 2.2, "GA-NARROW")]
    notes_h = 3 + 3.2 * len(nl) + 5 + 4
    tn, cn = ("TILE", "CPLG") if ctx.designer else ("SECTION", "EDGE")
    cols_wide = [("#", 8, "R"), (tn, 15, "L"), ("FLR", 9, "C"), ("X", 11, "R"), ("Y", 11, "R"), ("Z", 11, "R"), ("SIZE X×Y×Z", 22, "C"), ("MACH", 10, "R"), (cn, 10, "R")]
    cols_comp = [("#", 6, "R"), (tn, 13, "L"), ("FLR", 7, "C"), ("X", 9, "R"), ("Y", 9, "R"), ("Z", 8, "R"), ("SIZE", 18, "C"), (cn, 9, "R")]
    kx0, ky0, kx1, ky1 = ctx.ext                 # building, plus facility items outside the slab (hand-placed extractors)
    right_w = PANEL_W
    n_ckey = len({c["floor"] for c in ctx.cpl}) + 1
    # fixed blocks in the right column, bottom-up: title block, notes, legend, coupling table, module library
    mod_h = (5.2 + 3.9 * (len(ctx.modules) + 1) + 8) if ctx.modules else 0
    low_h = 68 + notes_h + 44 + (5.2 + 3.9 * (n_ckey + 1) + 8) + mod_h
    for sname, swd, sht in SHEETS:
        Lb, Bb, Rb, Tb = 20, 10, swd - 10, sht - 10
        avail = (Tb - 4) - (Bb + low_h) - 5.2
        fit = None
        for rh_t in (3.9, 3.6, 3.3, 3.0):
            per = int(avail / rh_t) - 1
            for cols_t in (cols_wide, cols_comp):
                tw_t = sum(c[1] for c in cols_t)
                nsub = max(1, (right_w - 4) // (tw_t + 3))
                if per * nsub >= len(tiles):
                    fit = (rh_t, cols_t, tw_t, per, math.ceil(len(tiles) / per) if per else 1)
                    break
            if fit:
                break
        if not fit and sname != SHEETS[-1][0]:
            continue
        rh_t, cols_t, tw_t, per, nblk = fit or (3.0, cols_comp, sum(c[1] for c in cols_comp), max(int(avail / 3.0) - 1, 1), 2)
        aw, ah = (Rb - right_w - 6) - (Lb + 4), (Tb - Bb) - 22
        best = None
        for ncol in range(1, len(panels) + 1):
            nrow = math.ceil(len(panels) / ncol)
            pw, ph = aw / ncol - 3, ah / nrow - 12
            if pw <= 10 or ph <= 10:
                continue
            kmin = max((kx1 - kx0 + 4) / pw, (ky1 - ky0 + 4) / ph)
            if best is None or kmin < best[0]:
                best = (kmin, ncol, nrow)
        if best:
            scale = next((s for s in SCALES if s / 1000 >= best[0] - 1e-9), SCALES[-1])
            if scale <= 2000:
                break
    kmin, ncol, nrow = best
    k = scale / 1000
    doc = new_doc(k)
    cv = Canvas(doc, k)
    sh = Sheet(cv, sname, swd, sht, k, 0.0, 0.0)
    Lb, Bb, Rb, Tb = frame(sh)
    if ctx.designer:
        sh.text(f"COMPOSITE BLUEPRINT KEY PLAN — {ctx.designer.upper()} DESIGNER ({ctx.S:.0f} m TILES)", Lb + 4, Tb - 6, 4.5, "A-ANNO-TEXT", "ML", "GA-BOLD")
        sh.text("Tile ids, placement order (#) and coupling count per tile. Dots = couplings to stitch after placing both tiles.", Lb + 4, Tb - 12, 2.4,
                "A-ANNO-TEXT", "ML", "GA-NARROW", color="#555555")
    else:
        sh.text(f"BUILD SECTION KEY PLAN — NO BLUEPRINT DESIGNER{f' AT TIER {ctx.tier}' if ctx.tier is not None else ''}: BUILD BY HAND "
                f"({ctx.S:.0f} m SECTIONS)", Lb + 4, Tb - 6, 4.5, "A-ANNO-TEXT", "ML", "GA-BOLD")
        sh.text("Section ids, build order (#) and edge crossings per section. Dots = belts and power crossing a section edge.", Lb + 4, Tb - 12, 2.4,
                "A-ANNO-TEXT", "ML", "GA-NARROW", color="#555555")
    aw = (Rb - right_w - 6) - (Lb + 4)
    ah = (Tb - Bb) - 22
    pw, ph = aw / ncol, ah / nrow
    M = lambda mm: mm * k  # noqa: E731
    cpl_by_floor = defaultdict(list)
    for c in ctx.cpl:
        cpl_by_floor[c["floor"]].append(c)
    for pi, (fid, fname, ffl) in enumerate(panels):
        ci, ri = pi % ncol, pi // ncol
        cx0 = Lb + 4 + ci * pw
        cy1 = Tb - 18 - ri * ph
        if fid == "SITE":
            site_panel(sh, ctx, cx0, cy1, pw, ph)
            continue
        # building origin for this panel (paper mm -> model metres)
        bw_mm, bh_mm = (kx1 - kx0) / k, (ky1 - ky0) / k
        ox_mm = cx0 + (pw - bw_mm) / 2 - kx0 / k
        oy_mm = cy1 - 10 - (ph - 14 - bh_mm) / 2 - bh_mm - ky0 / k
        O = (ox_mm * k, oy_mm * k)
        P = lambda x, y: (O[0] + x, O[1] + y)  # noqa: E731
        fi = next((i for i, f in enumerate(floors) if f["id"] == fid), None)
        fcol = FLOOR_COL[fi % len(FLOOR_COL)] if fi is not None else "#777777"
        cv.text(f"{fid}  {fname.upper()}  ·  FFL +{ffl:.1f}", P(kx0, 0)[0], P(0, ky1)[1] + M(5.5), M(3.0), "A-ANNO-TEXT", "ML", "GA-BOLD")
        ftiles = [t for t in tiles if t["floor"] == fid]
        for t in ftiles:
            x0, y0 = P(t["x0"], t["y0"])
            x1, y1 = P(t["x1"], t["y1"])
            cv.fillrect(x0, y0, x1, y1, "X-TILE", tint(fcol, 0.86 if t["row"] != "ST" else 0.6))
        cv.rect(*P(0, 0), *P(L, W), "A-WALL", lw=50)
        if ctx.has_stair:
            cv.rect(*P(st["x0"], st["y0"]), *P(st["x1"], st["y1"]), "A-FLOR-STRS", lw=35)
        for t in ftiles:
            x0, y0 = P(t["x0"], t["y0"])
            x1, y1 = P(t["x1"], t["y1"])
            cv.rect(x0, y0, x1, y1, "X-TILE", lw=35)
            n = ctx.tile_cpl.get(t["id"], 0)
            if t["row"] == "ST":
                cv.text(f"{t['id']} #{t['placeOrder']}", x0, y1 + M(1.0), M(2.0), "X-TILE", "BL", "GA-NBOLD")
                continue
            xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
            h1 = min(M(2.8), (x1 - x0) * 0.85 / tw(t["id"], 1, "GA-NBOLD"))
            cv.text(t["id"], xm, ym + h1 * 0.75, h1, "X-TILE", "MC", "GA-NBOLD")
            cv.text(f"#{t['placeOrder']}" + (f" · {n} {'cpl' if ctx.designer else 'edge'}" if n else ""), xm, ym - h1 * 0.75, min(M(2.1), h1 * 0.8), "X-TILE", "MC", "GA-NARROW", color="#333333")
        for c in cpl_by_floor.get(fid, []):
            cv.circle(P(c["x"], c["y"]), M(0.8), "X-CPLG", color={"belt": "#e65100", "power": "#d49a00", "lift": "#c2185b"}.get(c["kind"], CPL_COL.get(c["kind"], "#e65100")), lw=35)
        if fid != "RF":
            f = floors[fi]
            for m in f["machines"]:
                hw, hl = (m["l"] / 2, m["w"] / 2) if m.get("yaw", 0) % 180 else (m["w"] / 2, m["l"] / 2)
                if m.get("handPlaced"):     # not in any tile: dashed red, built by hand before the tiles go down
                    cv.rect(*P(m["x"] - hw, m["y"] - hl), *P(m["x"] + hw, m["y"] + hl), "M-EQPM-HAND", color="#c62828", lt="DASHED", lw=25)
                    lab_ = f"{m['tag']} HAND"
                    cv.text(lab_, *P(m["x"], m["y"]), min(M(1.8), hw * 2 * 0.8 / tw(lab_, 1, "GA-NBOLD")), "M-EQPM-HAND", "MC", "GA-NBOLD", color="#c62828")
                else:
                    cv.rect(*P(m["x"] - hw, m["y"] - hl), *P(m["x"] + hw, m["y"] + hl), "M-EQPM", color="#9e9e9e", lw=9)
        cv.text(f"{len([t for t in ftiles if t['row'] != 'ST'])} {ctx.tile_word}" + (" + stair" if ctx.has_stair else "")
                + f" · {len(cpl_by_floor.get(fid, []))} " + ("couplings" if ctx.designer else "edge crossings"), P(L, 0)[0], P(0, 0)[1] - M(3.0),
                M(2.0), "A-ANNO-TEXT", "MR", "GA-NARROW", color="#555555")
    # placement schedule (right column, above the title block if it would not fit beside)
    tx0 = Rb - right_w + 2
    rows = []
    for t in tiles:
        sz = t.get("size") or [t["x1"] - t["x0"], t["y1"] - t["y0"], t["z1"] - t["z0"]]
        off = t.get("offset") or [t["x0"], t["y0"], t["ffl"]]
        rows.append([str(t.get("placeOrder", "")), t["id"], t["floor"], fmt(off[0]), fmt(off[1]), fmt(off[2]), "×".join(fmt(v) for v in sz),
                     str(len(t.get("machines", []))), str(ctx.tile_cpl.get(t["id"], 0))])
    if len(cols_t) == len(cols_comp):
        rows = [r[:7] + r[8:] for r in rows]          # compact schedule drops the machine count
    tb_top = Bb + 68
    ytop = Tb - 4
    per = max(per, 1)
    chunks = [rows[i:i + per] for i in range(0, len(rows), per)]
    room = max(1, (right_w - 4) // (tw_t + 3))
    if len(chunks) > room:
        warnings.append(f"keyplan: placement schedule truncated to {room * per} of {len(rows)} tiles")
        chunks = chunks[:int(room)]
    per = len(chunks[0]) if chunks else 0
    for i, ch in enumerate(chunks):
        table(sh, tx0 + i * (tw_t + 3), ytop, cols_t, ch, title=("TILE PLACEMENT SCHEDULE" if ctx.designer else "BUILD ORDER (SECTIONS)")
              + (f" ({i + 1}/{len(chunks)})" if len(chunks) > 1 else ""),
              rh=rh_t, h=min(2.1, rh_t * 0.56))
    sh.line(Rb - right_w, Bb, Rb - right_w, Tb, "A-ANNO-TTLB", lw=50)
    y = tb_top + 3 + 3.2 * len(nl) + 5
    notes_top = y + 2
    sh.text("NOTES", Rb - right_w + 3, y, 2.6, "A-ANNO-NOTE", "ML", "GA-BOLD")
    last = None
    for i, ln in nl:
        y -= 3.2
        if i != last:
            sh.text(f"{i + 1}.", Rb - right_w + 3, y, 2.2, "A-ANNO-NOTE", "ML", "GA-NARROW")
            last = i
        sh.text(ln, Rb - right_w + 8, y, 2.2, "A-ANNO-NOTE", "ML", "GA-NARROW")
    # couplings by floor + legend, anchored above the notes
    cnt = defaultdict(Counter)
    for c in ctx.cpl:
        cnt[c["floor"]][c["kind"]] += 1
    ckinds = ["belt", "lift", "power"] + [kk for kk in ("pipe", "rail") if any(c["kind"] == kk for c in ctx.cpl)]
    crow = [[fid, *(str(cnt[fid][kk]) for kk in ckinds), str(sum(cnt[fid].values()))] for fid, _, _ in panels if fid in cnt]
    crow.append(["TOTAL", *(str(sum(cnt[f_][kk] for f_ in cnt)) for kk in ckinds), str(len(ctx.cpl))])
    n_leg = 6
    ylow = notes_top + 7 + n_leg * 5.0 + 6 + 8 + 5.2 + rh_t * (len(crow) + 1)
    if ctx.modules:
        mrows = [[m["code"], m["label"], str(m["uses"]), rows_compact(m["rows"])] for m in ctx.modules]
        table(sh, tx0, ylow + 8 + 5.2 + rh_t * (len(mrows) + 1), [("CODE", 20, "L"), ("MODULE (machines per row)", 58, "L"), ("USES", 11, "R"), ("ROWS", 78, "L")],
              mrows, title=f"MODULE LIBRARY  ({len(ctx.modules)} distinct, {sum(m['uses'] for m in ctx.modules)} rows)", rh=rh_t, h=min(2.1, rh_t * 0.56))
    ylow = table(sh, tx0, ylow, [("FLOOR", 16, "L"), *((kk.upper(), 14 if len(ckinds) <= 3 else 11, "R") for kk in ckinds), ("TOTAL", 14, "R")], crow,
                 title="COUPLINGS TO STITCH" if ctx.designer else "SECTION-EDGE CROSSINGS", rh=rh_t) - 8
    sh.text("LEGEND", tx0, ylow, 2.8, "A-ANNO-LEGN", "ML", "GA-BOLD")
    leg = [("fill", tint(FLOOR_COL[0], 0.86), "Blueprint tile (fill = floor colour), id + placement order #" if ctx.designer
            else "Build section (fill = floor colour), id + build order #; no designer")]
    if ctx.has_stair:
        leg.append(("fill", tint(FLOOR_COL[0], 0.6), f"Stair tower {ctx.tile_word[:-1]} (built first on each floor)"))
    elif ctx.hand:
        leg.append(("hand", "#c62828", "HAND: placed by hand, not in any tile (build first)"))
    leg += [
           ("dot", "#e65100", "Belt coupling: 2 m gap at the tile cut" if ctx.designer else "Belt crossing a section edge (build through)"),
           ("dot", "#c2185b", "Lift coupling: riser through a lift floor hole" if ctx.designer else "Riser through a lift floor hole"),
           ("dot", "#d49a00", "Power coupling: wire crossing a tile cut" if ctx.designer else "Power wire crossing a section edge"),
           ("mach", "#9e9e9e", "Machine footprint (for orientation)")]
    for kind, col, lab in leg:
        ylow -= 5.0
        if kind == "fill":
            sh.fill(tx0, ylow - 1.8, tx0 + 9, ylow + 1.8, "A-ANNO-LEGN", col)
            sh.rect(tx0, ylow - 1.8, tx0 + 9, ylow + 1.8, "X-TILE", lw=25)
        elif kind == "dot":
            sh.cv.circle(sh.P(tx0 + 4.5, ylow), 1.0 * k, "X-CPLG", color=col, lw=35)
        elif kind == "hand":
            sh.rect(tx0 + 1, ylow - 1.6, tx0 + 8, ylow + 1.6, "M-EQPM-HAND", color=col, lt="DASHED", lw=25)
        else:
            sh.rect(tx0 + 1, ylow - 1.6, tx0 + 8, ylow + 1.6, "M-EQPM", color=col, lw=13)
        sh.text(lab, tx0 + 12, ylow, 2.2, "A-ANNO-LEGN", "ML", "GA-NARROW")
    info = ctx.info(("COMPOSITE BLUEPRINT KEY PLAN" if ctx.designer else "BUILD SECTION KEY PLAN (NO DESIGNER)")
                    + (f" - {ctx.kind_title('')}" if ctx.fkind != "production" else "")
                    + (f" - TYPICAL CELL × {ctx.cells}" if ctx.cells > 1 else ""), f"{ctx.code}-X-001", ctx.nF + 1, f"1:{scale} @ {sname}")
    title_block(sh, Rb - PANEL_W, Bb, PANEL_W, info)
    rec = save_dxf(doc, os.path.join(outdir, "keyplan.dxf"), summary, warnings)
    rec.update({"sheet": sname, "scale": f"1:{scale}"})
    render(doc, sh.box(), (swd, sht), os.path.join(outdir, "keyplan.png"))
    summary["files"] += ["keyplan.dxf", "keyplan.png"]


# ======================================================================== process flow diagram
def pfd_flows(lay, ctx):
    """PFD flows from the plan's steps (schema 2: inputs[].sources, by-products) when the layout has no flow list (process
    blocks). Steps are keyed by recipe. A by-product gets its own stream id (B-<item>), apart from the product stream of the
    same item; a flow from a step to one at the same or an earlier level is a recycle (drawn as a return line, not levelled).
    Returns (flows, streams by id, stream colours, recycle flows)."""
    streams = dict(ctx.streams)
    scol = dict(ctx.scol)
    by_item = {}
    for sid_, s_ in ctx.streams.items():
        by_item.setdefault(s_["item"], sid_)
    key = {st["item"]: st.get("recipe") or st["item"] for st in lay["steps"]}
    level = {st["item"]: st.get("level", 1) for st in lay["steps"]}
    flows, recycle = [], []

    def sid_for(item, kind, src):
        if kind == "byproduct":
            sid_ = "B-" + re.sub(r"[^A-Z0-9]+", "-", item.upper()).strip("-")
            if sid_ in streams and streams[sid_].get("from") not in (None, src):
                sid_ += "-" + re.sub(r"[^A-Z0-9]+", "-", src.upper()).strip("-")[:8]
        else:
            sid_ = by_item.get(item) or ("R-" if kind == "raw" else "X-" if kind == "external" else "S-") + re.sub(r"[^A-Z0-9]+", "-", item.upper()).strip("-")
        if sid_ not in streams:
            base_ = by_item.get(item)
            streams[sid_] = {"id": sid_, "item": item, "kind": "fluid" if any(i_.get("fluid") for st in lay["steps"] for i_ in st.get("inputs", []) if i_["item"] == item) else kind,
                             "rate": 0.0, "tier": "", "segments": [], "from": src, "byproduct": kind == "byproduct"}
            scol[sid_] = shade_hex(scol[base_], 0.62) if base_ in scol and kind == "byproduct" else STREAM_PAL[len(scol) % len(STREAM_PAL)]
        return sid_

    for st in lay["steps"]:
        for i_ in st.get("inputs", []):
            tier_ = i_.get("pipe") if i_.get("fluid") else i_.get("belt")
            for src in i_.get("sources", []):
                kind = src.get("kind")
                if kind == "raw":
                    frm = "RAW:" + i_["item"]
                elif kind == "external":
                    frm = "EXT:" + i_["item"]
                else:
                    frm = key.get(src.get("from"), src.get("from"))
                sid_ = sid_for(i_["item"], kind, frm)
                fl = {"from": frm, "to": key[st["item"]], "item": i_["item"], "rate": src.get("perMin", 0), "stream": sid_, "fluid": bool(i_.get("fluid")),
                      "tier": tier_ or "", "kind": kind}
                streams[sid_]["rate"] = streams[sid_].get("rate", 0) if sid_ in ctx.streams else streams[sid_]["rate"] + fl["rate"]
                if not streams[sid_].get("tier"):
                    streams[sid_]["tier"] = tier_ or ""
                if kind in ("product", "byproduct") and level.get(src.get("from"), 0) >= level.get(st["item"], 0):
                    fl["recycle"] = True
                    recycle.append(fl)
                else:
                    flows.append(fl)
    for p_ in lay.get("products", []):
        for src in p_.get("from", []) or [{"from": p_["item"], "perMin": p_["perMin"]}]:
            frm = key.get(src.get("from"), src.get("from"))
            flows.append({"from": frm, "to": "OUT", "item": p_["item"], "rate": src.get("perMin", p_["perMin"]), "stream": sid_for(p_["item"], "product", frm),
                          "fluid": bool(p_.get("fluid")), "tier": streams.get(by_item.get(p_["item"]), {}).get("tier", ""), "kind": "product"})
    # a layout stream with by-product split-offs (B-<item>) carries only what its own flows carry: the layout's rate counts
    # the by-product too (S-WATER 180 = 120 fresh + 60 recycled; S-SILICA 150 = 100 + 50), the PFD draws them apart
    split = {s_["item"] for s_ in streams.values() if s_.get("byproduct")}
    for sid_ in ctx.streams:
        if streams[sid_]["item"] in split:
            carried = [fl["rate"] for fl in flows + recycle if fl["stream"] == sid_]
            if carried:
                streams[sid_] = dict(streams[sid_], rate=round(sum(carried), 3))
    return flows, streams, scol, recycle


def pfd_rate(fl, s):
    """Flow label: items in /min with the belt tier; fluids in m³/min with the pipe tier."""
    fluid = fl.get("fluid") or s.get("kind") == "fluid"
    tier_ = fl.get("tier") or (s.get("tier") if fluid else "") or ("Mk1" if fluid else tier_of(fl["rate"]))
    return f"{fmt(fl['rate'])} m³/min {tier_} pipe" if fluid else f"{fmt(fl['rate'])}/min {tier_ or tier_of(fl['rate'])}"


def pfd_sheet(ctx, outdir, summary, warnings):
    lay = ctx.lay
    flows = lay["flows"]
    steps = ctx.steps
    streams_, scol_, recycle = ctx.streams, ctx.scol, []
    keyed = not flows and any(i_.get("sources") for st in lay["steps"] for i_ in st.get("inputs", []))
    if keyed:   # a process block: flows from the steps, keyed by recipe
        flows, streams_, scol_, recycle = pfd_flows(lay, ctx)
    fports = {p_["item"]: p_ for p_ in ctx.ports if p_.get("dir") == "in"}
    floor_idx = {f["id"]: i for i, f in enumerate(lay["floors"])}
    nodes = {}
    for r in lay.get("raw", []):
        nodes["RAW:" + r["item"]] = {"kind": "raw", "item": r["item"], "raw": r}
    for fl in flows:
        if fl["from"].startswith("RAW:") and fl["from"] not in nodes:
            nodes[fl["from"]] = {"kind": "raw", "item": fl["from"][4:], "raw": {}}
        if fl["from"].startswith("EXT:") and fl["from"] not in nodes:
            nodes[fl["from"]] = {"kind": "raw", "item": fl["from"][4:], "raw": {"perMin": fl["rate"]}, "external": True}
    for s in lay["steps"]:
        nodes[(s.get("recipe") or s["item"]) if keyed else s["item"]] = {"kind": "step", "item": s["item"], "step": s}
    stepkey = {((s.get("recipe") or s["item"]) if keyed else s["item"]): s for s in lay["steps"]}
    # one sink per product stream: P-01 (the target) -> "OUT", by-products / calibration outputs -> "OUT:P-02" ...
    target = lay["meta"].get("target", "")
    flows = [dict(fl, to=("OUT" if fl.get("item") == target or fl.get("stream") == "P-01" else f"OUT:{fl.get('stream')}")) if fl["to"] == "OUT" else fl
             for fl in flows]
    nodes["OUT"] = {"kind": "out", "item": target, "rate": lay["meta"].get("ratePerMin", 0), "sid": "P-01", "main": True}
    for fl in flows:
        if fl["to"].startswith("OUT:"):
            nodes[fl["to"]] = {"kind": "out", "item": fl["item"], "rate": fl["rate"], "sid": fl["stream"], "main": False}
    preds = defaultdict(set)
    for fl in flows:
        preds[fl["to"]].add(fl["from"])
    lvl = {}

    def level(n, depth=0):
        if n in lvl:
            return lvl[n]
        if n.startswith("RAW:") or depth > 50:
            lvl[n] = 0
        else:
            lvl[n] = 1 + max([level(p, depth + 1) for p in preds[n]] or [0])
        return lvl[n]

    for n in nodes:
        level(n)
    maxl = max(lvl.values())
    for n in nodes:
        if nodes[n]["kind"] == "out":
            lvl[n] = maxl          # every output (product, by-product, calibration sink) in the rightmost column
    # streams: one source, several targets
    sflows = defaultdict(list)
    for fl in flows:
        sflows[fl["stream"]].append(fl)
    H, GAP, BW = {}, 8.0, 34.0
    for n, d in nodes.items():
        nin = len(preds[n])
        H[n] = max(24.0, 10.0 * nin + 4) if d["kind"] == "step" else (15.0 if d["kind"] == "raw" else 17.0)
    succ, pred = defaultdict(list), defaultdict(list)
    dummies = {}
    for sid, fls in sorted(sflows.items()):
        src = fls[0]["from"]
        a = lvl[src]
        tmax = max(lvl[fl["to"]] for fl in fls)
        chain = {a: src}
        for l in range(a + 1, tmax):
            dn = f"D:{sid}:{l}"
            dummies[dn] = sid
            nodes[dn] = {"kind": "dummy", "stream": sid}
            lvl[dn] = l
            H[dn] = 5.0
            chain[l] = dn
            succ[chain[l - 1]].append(dn)
            pred[dn].append(chain[l - 1])
        for fl in fls:
            p = chain[lvl[fl["to"]] - 1] if lvl[fl["to"]] - 1 in chain else src
            succ[p].append(fl["to"])
            pred[fl["to"]].append(p)
    levels = defaultdict(list)
    for n in sorted(nodes, key=lambda n: (nodes[n]["kind"] != "raw", floor_idx.get(stepkey.get(n, steps.get(n, {})).get("floor"), 0), n)):
        levels[lvl[n]].append(n)
    L_ = sorted(levels)

    def crossings():
        tot = 0
        for l in L_[:-1]:
            pos_a = {n: i for i, n in enumerate(levels[l])}
            pos_b = {n: i for i, n in enumerate(levels[l + 1])} if l + 1 in levels else {}
            es = [(pos_a[u], pos_b[v]) for u in levels[l] for v in succ[u] if v in pos_b]
            tot += sum(1 for i in range(len(es)) for j in range(i) if (es[i][0] - es[j][0]) * (es[i][1] - es[j][1]) < 0)
        return tot

    best = (crossings(), {l: list(v) for l, v in levels.items()})
    for it in range(8):
        rng = L_[1:] if it % 2 == 0 else L_[-2::-1]
        for l in rng:
            ref = {n: i for i, n in enumerate(levels[l - 1 if it % 2 == 0 else l + 1])} if (l - 1 if it % 2 == 0 else l + 1) in levels else {}
            cur = {n: i for i, n in enumerate(levels[l])}

            def bary(n):
                nb = [ref[p] for p in (pred[n] if it % 2 == 0 else succ[n]) if p in ref]
                return sum(nb) / len(nb) if nb else cur[n]
            levels[l].sort(key=lambda n: (bary(n), cur[n]))
        c = crossings()
        if c < best[0]:
            best = (c, {l: list(v) for l, v in levels.items()})
    levels = defaultdict(list, best[1])
    # vertical positions (y down, mm)
    y = {}
    for l in L_:
        acc = 0.0
        for n in levels[l]:
            y[n] = acc + H[n] / 2
            acc += H[n] + GAP

    def pack(ids, desired):
        out, prev = {}, None
        for n in ids:
            c = desired[n] if prev is None else max(desired[n], prev + GAP + H[n] / 2)
            out[n] = c
            prev = c + H[n] / 2
        d = sum(desired[n] - out[n] for n in ids) / max(len(ids), 1)
        return {n: v + min(d, 0) for n, v in out.items()} if d < 0 else out

    for it in range(6):
        seq = L_[1:] if it % 2 == 0 else L_[-2::-1]
        for l in seq:
            desired = {}
            for n in levels[l]:
                nb = pred[n] if it % 2 == 0 else succ[n]
                desired[n] = sum(y[p] for p in nb) / len(nb) if nb else y[n]
            y.update(pack(levels[l], desired))
    # close empty horizontal bands (no block or pass-through in any column): barycentre sweeps let weakly linked
    # groups drift apart, and only vertical channel runs cross such a band, so it can shrink to 2 gaps
    iv = sorted((y[n] - H[n] / 2, y[n] + H[n] / 2) for n in nodes)
    cuts, end = [], iv[0][1]
    for a_, b_ in iv[1:]:
        if a_ - end > 3 * GAP:
            cuts.append((end, a_ - end - 2 * GAP))
        end = max(end, b_)
    if cuts:
        for n in y:
            y[n] -= sum(d_ for yc, d_ in cuts if y[n] > yc)
    top = min(y[n] - H[n] / 2 for n in nodes)
    for n in y:
        y[n] -= top
    total_h = max(y[n] + H[n] / 2 for n in nodes)
    total_h += (8.0 + 4.0 * len(recycle)) if recycle else 0.0   # room for the recycle return lines under the blocks
    # ports: inputs on the left (sorted by the arriving y), output at the block's right middle
    in_port = {}
    for n in nodes:
        if nodes[n]["kind"] in ("step", "out"):
            ps = sorted(pred[n], key=lambda p: (y[p], p))
            for i, p in enumerate(ps):
                in_port[(p, n)] = y[n] - H[n] / 2 + H[n] * (i + 1) / (len(ps) + 1)

    def yport(u, v):
        return in_port.get((u, v), y[v])

    # channels: per level l, the streams passing to l+1
    stream_of = {}
    for sid, fls in sflows.items():
        stream_of[fls[0]["from"], sid] = True
    chan = defaultdict(list)    # l -> [(sid, y_in, [ys out], [(target, y, flow)])]
    for sid, fls in sorted(sflows.items()):
        src = fls[0]["from"]
        a = lvl[src]
        tmax = max(lvl[fl["to"]] for fl in fls)
        for l in range(a, tmax):
            u = src if l == a else f"D:{sid}:{l}"
            yin = y[u]
            outs = []
            nxt = f"D:{sid}:{l + 1}"
            if nxt in nodes:
                outs.append(("dummy", nxt, y[nxt], None))
            for fl in fls:
                if lvl[fl["to"]] == l + 1:
                    outs.append(("target", fl["to"], yport(u, fl["to"]), fl))
            chan[l].append({"sid": sid, "u": u, "yin": yin, "outs": outs})
    label_h = 2.0
    tracks, cw = {}, {}
    for l in L_[:-1]:
        ents = sorted(chan[l], key=lambda e: (e["yin"], e["sid"]))
        used = []
        for e in ents:
            ys = [e["yin"]] + [o[2] for o in e["outs"]]
            iv = (min(ys) - 1.5, max(ys) + 1.5)
            for ti, ivs in enumerate(used):
                if all(iv[1] < a or iv[0] > b for a, b in ivs):
                    ivs.append(iv)
                    tracks[l, e["sid"]] = ti
                    break
            else:
                used.append([iv])
                tracks[l, e["sid"]] = len(used) - 1
        lab_w = max([tw(f"{e['sid']} {streams_[e['sid']]['item']}", label_h, "GA-NARROW") for e in ents for o in e["outs"] if o[0] == "target"] +
                    [tw(pfd_rate(o[3], streams_[e["sid"]]), label_h, "GA-NARROW") for e in ents for o in e["outs"] if o[0] == "target"] + [8])
        cw[l] = 4 + 2.4 * max(len(used), 1) + lab_w + 4.5
    xcol, x = {}, 0.0
    for l in L_:
        xcol[l] = x
        x += BW + cw.get(l, 0)
    total_w = x - cw.get(L_[-1], 0)
    # sheet
    tab_rows = len(lay["streams"])
    tab_h = 5.2 + 4.0 * (tab_rows + 1)
    for sname, swd, sht in SHEETS:
        Lb, Bb, Rb, Tb = 20, 10, swd - 10, sht - 10
        need_h = 24 + total_h + 14 + max(tab_h, 76) + 6
        if total_w <= (Rb - Lb) - 10 and need_h <= (Tb - Bb):
            break
    k = 1.0
    nfl = len(lay["floors"])
    avail = (sht - 20) - 24 - 14 - max(tab_h, 76) - (5.2 + 4.0 * (nfl + 2)) - 10
    spread = max(1.0, min(1.7, avail / max(total_h, 1)))
    if spread > 1.0:
        for n in y:
            y[n] *= spread
        for key in in_port:
            in_port[key] *= spread
        for l in chan:
            for e in chan[l]:
                e["yin"] *= spread
                e["outs"] = [(a, b_, c_ * spread, d_) for a, b_, c_, d_ in e["outs"]]
        total_h *= spread
    doc = new_doc(k, units=4)
    cv = Canvas(doc, k)
    sh = Sheet(cv, sname, swd, sht, k, 0.0, 0.0)
    Lb, Bb, Rb, Tb = frame(sh)
    sh.text(f"PROCESS FLOW DIAGRAM — {lay['meta'].get('target', '').upper()} {fmt(lay['meta'].get('ratePerMin', 0))}/min", Lb + 4, Tb - 6, 4.5,
            "A-ANNO-TEXT", "ML", "GA-BOLD")
    sh.text(("Blocks = process steps (one per recipe) in columns by process level (raw left, product right), coloured by floor. Lines = streams "
             "(id · item, rate · belt tier; fluids in m³/min · pipe tier). B-xx = by-product streams; recycles return under the blocks.") if keyed else
            "Blocks = process steps in columns by process level (raw left, product right), coloured by floor. Lines = streams (id · item, rate · belt tier).",
            Lb + 4, Tb - 12, 2.3, "A-ANNO-TEXT", "ML", "GA-NARROW", color="#555555")
    # floor legend
    lx = Rb - 6
    for i in reversed(range(len(lay["floors"]))):
        fl = lay["floors"][i]
        t = f"{fl['id']} {fl['name']}"
        wdt = tw(t, 2.2, "GA-NARROW") + 9
        lx -= wdt
        sh.fill(lx, Tb - 8, lx + 6, Tb - 4, "M-PROC-EQPM", tint(FLOOR_COL[i % len(FLOOR_COL)], 0.25))
        sh.rect(lx, Tb - 8, lx + 6, Tb - 4, "M-PROC-EQPM", lw=18)
        sh.text(t, lx + 7.5, Tb - 6, 2.2, "M-PROC-EQPM", "ML", "GA-NARROW")
    X0 = Lb + ((Rb - Lb) - total_w) / 2
    Y0 = Tb - 22

    def PX(xx):
        return X0 + xx

    def PY(yy):
        return Y0 - yy

    for n, d in nodes.items():
        if d["kind"] == "dummy":
            continue
        l = lvl[n]
        x0, x1 = PX(xcol[l]), PX(xcol[l] + BW)
        y1_, y0_ = PY(y[n] - H[n] / 2), PY(y[n] + H[n] / 2)
        if d["kind"] == "step":
            s = d["step"]
            fi = floor_idx.get(s.get("floor"), 0)
            fc = FLOOR_COL[fi % len(FLOOR_COL)]
            sh.fill(x0, y0_, x1, y1_, "M-PROC-EQPM", tint(fc, 0.82))
            sh.fill(x0, y1_ - 4.6, x1, y1_, "M-PROC-EQPM", tint(fc, 0.25))
            sh.rect(x0, y0_, x1, y1_, "M-PROC-EQPM", lw=35)
            sh.line(x0, y1_ - 4.6, x1, y1_ - 4.6, "M-PROC-EQPM", lw=18)
            sh.text(f"{s.get('floor', '')}  ·  {s.get('tag', '')}  ·  level {s.get('level', l)}", x0 + 1.5, y1_ - 2.3, 2.0, "M-PROC-EQPM", "ML", "GA-NBOLD", wmax=BW - 3)
            sh.text(s["item"], (x0 + x1) / 2, y1_ - 8.2, 2.7, "M-PROC-EQPM", "MC", "GA-NBOLD", wmax=BW - 2.5)
            sh.text(f"{s['machines']}× {s['machine']} @ {pct(s.get('clock', 1))}", (x0 + x1) / 2, y1_ - 12.0, 2.0, "M-PROC-EQPM", "MC", "GA-NARROW", wmax=BW - 2.5)
            sh.text(f"{fmt(s.get('ratePerMin', 0))}/min  ·  {fmt(s.get('powerMW', 0))} MW", (x0 + x1) / 2, y1_ - 15.4, 2.0, "M-PROC-EQPM", "MC", "GA-NARROW", wmax=BW - 2.5)
            sh.text(f"recipe: {s.get('recipe', '')}", (x0 + x1) / 2, y1_ - 18.8, 1.8, "M-PROC-EQPM", "MC", "GA-NARROW", color="#555555", wmax=BW - 2.5)
        elif d["kind"] == "raw":
            r = d.get("raw") or {}
            sh.fill(x0, y0_, x1, y1_, "M-PROC-EQPM", "#eceff1")
            sh.rect(x0, y0_, x1, y1_, "M-PROC-EQPM", lw=35)
            sh.fill(x0, y0_, x0 + 2.2, y1_, "M-PROC-EQPM", "#546e7a")
            pt_ = fports.get(d["item"]) or {}
            fluid_ = r.get("fluid") or r.get("kind") == "water"
            if d.get("external"):
                dk_ = next((x_ for x_ in (ctx.fac.get("docks") or {}).get("input", []) if x_.get("item") == d["item"]), None)
                src_ = f"input dock {dk_['tag']}" if dk_ else "input dock"
            elif pt_.get("via") == "link" or pt_.get("link"):
                src_ = f"by {pt_['link']}" if pt_.get("link") else "by link"
            elif r.get("kind") == "water" or d["item"] == "Water":
                src_ = f"{r.get('extractors', 1)}× water extractor"
            elif fluid_:
                src_ = f"{r.get('extractors', 1)}× extractor"
            else:
                src_ = f"{r['minersMk2Normal']}× miner Mk2" if r.get("minersMk2Normal") else ""
            sh.text(("IN  " if d.get("external") else "RAW  ") + d["item"], x0 + 4, y1_ - 4, 2.6, "M-PROC-EQPM", "ML", "GA-NBOLD", wmax=BW - 5)
            sh.text(f"{fmt(r.get('perMin', 0))}{' m³' if fluid_ else ''}/min" + (f"  ·  {src_}" if src_ else ""), x0 + 4, y1_ - 9, 2.0,
                    "M-PROC-EQPM", "ML", "GA-NARROW", wmax=BW - 5)
        else:
            sh.fill(x0, y0_, x1, y1_, "M-PROC-EQPM", "#263238" if d["main"] else "#546e7a")
            sh.text("PRODUCT OUT" if d["main"] else f"OUTPUT {d['sid']}", (x0 + x1) / 2, y1_ - 4.5, 2.4, "M-PROC-EQPM", "MC", "GA-NBOLD", color="#ffffff", wmax=BW - 2)
            sh.text(f"{d['item']}", (x0 + x1) / 2, y1_ - 8.6, 2.2, "M-PROC-EQPM", "MC", "GA-NARROW", color="#ffffff", wmax=BW - 2)
            sh.text(f"{fmt(d['rate'])}/min  ·  dispatch L1", (x0 + x1) / 2, y1_ - 12.4, 2.0, "M-PROC-EQPM", "MC", "GA-NARROW", color="#ffffff")
    for l in L_[:-1]:
        for e in chan[l]:
            sid = e["sid"]
            col = scol_.get(sid)
            xt = PX(xcol[l] + BW + 4 + 2.4 * tracks[l, sid] + 1.2)
            xs = PX(xcol[l] + BW)
            ys = [e["yin"]] + [o[2] for o in e["outs"]]
            sh.cv.line((xs, PY(e["yin"])), (xt, PY(e["yin"])), "M-PROC-FLOW", **{"color": col, "lw": 35})
            if len(set(round(v, 3) for v in ys)) > 1:
                sh.cv.line((xt, PY(min(ys))), (xt, PY(max(ys))), "M-PROC-FLOW", color=col, lw=35)
            if len(e["outs"]) > 1:
                for o in e["outs"]:
                    if abs(o[2] - e["yin"]) > 0.01 or True:
                        sh.cv.circle((xt, PY(o[2])), 0.55, "M-PROC-FLOW", color=col, lw=35)
            xn = PX(xcol[l + 1])
            for kind, v, yy, fl in e["outs"]:
                sh.cv.line((xt, PY(yy)), (xn - (2.6 if kind == "target" else 0), PY(yy)), "M-PROC-FLOW", color=col, lw=35)
                if kind == "dummy":
                    sh.cv.line((xn, PY(yy)), (xn + BW, PY(yy)), "M-PROC-FLOW", color=col, lw=35)
                    sh.text(f"{sid}", xn + BW / 2, PY(yy) + 0.9, 1.8, "M-PROC-IDEN", "BC", "GA-NBOLD", color=col)
                else:
                    sh.cv.arrow((xn, PY(yy)), (1, 0), 2.6, "M-PROC-FLOW", col)
                    s = streams_[sid]
                    sh.text(f"{sid} {s['item']}", xn - 3.2, PY(yy) + 0.8, label_h, "M-PROC-IDEN", "BR", "GA-NARROW", color=col)
                    sh.text(pfd_rate(fl, s), xn - 3.2, PY(yy) - 0.8, label_h, "M-PROC-IDEN", "TR", "GA-NARROW", color="#333333")
    # recycle flows (a by-product back to an earlier step): a return line under the diagram, into the bottom of the target block
    yr = max([y[n] + H[n] / 2 for n in nodes if nodes[n]["kind"] != "dummy"] or [0.0]) + 5.0
    for i_, fl in enumerate(recycle):
        if fl["from"] not in nodes or fl["to"] not in nodes:
            continue
        col = scol_.get(fl["stream"], "#555555")
        ls_, lt_ = lvl[fl["from"]], lvl[fl["to"]]
        # out of the source's right side near its bottom, down under every block, back left, up the gap left of the target
        # column, into the target's left side near its bottom (clear of the blocks stacked in either column)
        ya_ = PY(y[fl["from"]] + H[fl["from"]] / 2 - 2.5 - 1.5 * i_)
        yb_ = PY(y[fl["to"]] + H[fl["to"]] / 2 - 2.5 - 1.5 * i_)
        xa_ = PX(xcol[ls_] + BW + 1.2 + 0.8 * i_)
        xb_ = PX(xcol[lt_] - 1.6 - 0.8 * i_)
        yy_ = PY(yr + 4.0 * i_)
        sh.cv.line((PX(xcol[ls_] + BW), ya_), (xa_, ya_), "M-PROC-FLOW", color=col, lw=35)
        sh.cv.line((xa_, ya_), (xa_, yy_), "M-PROC-FLOW", color=col, lw=35)
        sh.cv.line((xa_, yy_), (xb_, yy_), "M-PROC-FLOW", color=col, lw=35)
        sh.cv.line((xb_, yy_), (xb_, yb_), "M-PROC-FLOW", color=col, lw=35)
        sh.cv.line((xb_, yb_), (PX(xcol[lt_]) - 2.6, yb_), "M-PROC-FLOW", color=col, lw=35)
        sh.cv.arrow((PX(xcol[lt_]), yb_), (1, 0), 2.6, "M-PROC-FLOW", col)
        sh.text(f"{fl['stream']} {fl['item']} {pfd_rate(fl, streams_[fl['stream']])} · recycle from {fl['from']}", (xa_ + xb_) / 2, yy_ - 0.8, label_h,
                "M-PROC-IDEN", "TC", "GA-NARROW", color=col)
    # stream table
    srows = []
    stepfloor = {**{s["item"]: s.get("floor", "") for s in lay["steps"]}, **{k_: s_.get("floor", "") for k_, s_ in stepkey.items()}}
    for fl in recycle:
        sflows[fl["stream"]].append(fl)
    for s in (list(streams_.values()) if keyed else lay["streams"]):
        fls = sflows.get(s["id"], [])
        src = fls[0]["from"] if fls else ""
        to = ", ".join(sorted({("OUT" if fl["to"].startswith("OUT") else f"{fl['to']} ({stepfloor.get(fl['to'], '')})" + (" recycle" if fl.get("recycle") else "")) for fl in fls}))
        kind_ = "by-product" if s.get("byproduct") else s["kind"]
        srows.append([scol_[s["id"]], s["id"], s["item"], kind_, fmt(s["rate"]) + (" m³" if s["kind"] == "fluid" else ""), s["tier"],
                      ("RAW intake L1" if src.startswith("RAW:") else "input dock" if src.startswith("EXT:") else f"{src} ({stepfloor.get(src, '')})" if src else ""), to,
                      " ".join(f"{'▲' if g['dir'] == 'up' else '▼'}L{g['from'] + 1}→L{g['to'] + 1} {fmt(g['rate'])} {g['tier']}" for g in s.get("segments", []))])
    ty = Y0 - total_h - 12
    tw_avail = (Rb - PANEL_W - 6) - (Lb + 4)
    cols = [("", 6, "C"), ("STREAM", 13, "L"), ("ITEM", 30, "L"), ("KIND", 13, "L"), ("/min", 11, "R"), ("TIER", 9, "C"), ("FROM", 42, "L"), ("TO", 70, "L")]
    cols.append(("RISER SEGMENTS (floor to floor, rate, tier)", max(30, tw_avail - sum(c[1] for c in cols)), "L"))
    yb = table(sh, Lb + 4, ty, cols, srows, title="STREAM TABLE", rh=4.0, swatch=True) - 6
    frows = []
    for i, fl in enumerate(lay["floors"]):
        ins = sorted({s["id"] for s in lay["streams"] if any(g["to"] == i for g in s["segments"]) or (s["kind"] == "raw" and i == 0)})
        outs = sorted({s["id"] for s in lay["streams"] if any(g["from"] == i for g in s["segments"]) or (s["kind"] == "product" and i == 0)})
        fsteps = fl["steps"] or [s_.get("recipe") or s_["item"] for s_ in lay["steps"] if s_.get("floor") == fl["id"]]
        frows.append([tint(FLOOR_COL[i % len(FLOOR_COL)], 0.25), fl["id"], fl["name"], ", ".join(fsteps), str(len(fl["machines"])), fmt(fl.get("powerMW", 0)),
                      " ".join(ins), " ".join(outs)])
    fcols = [("", 6, "C"), ("FLOOR", 12, "L"), ("NAME", 40, "L"), ("STEPS", 110, "L"), ("MACH", 11, "R"), ("MW", 12, "R"), ("STREAMS IN", 60, "L"), ("STREAMS OUT", 60, "L")]
    if yb - 5.2 - 4.0 * (len(frows) + 1) > Bb + 3:
        table(sh, Lb + 4, yb, fcols, frows, title="FLOOR SUMMARY (block colour = floor)", rh=4.0, swatch=True)
    info = ctx.info("PROCESS FLOW DIAGRAM", f"{ctx.code}-M-001", ctx.nF + 2, "NTS (schematic)", units="mm")
    title_block(sh, Rb - PANEL_W, Bb, PANEL_W, info)
    rec = save_dxf(doc, os.path.join(outdir, "pfd.dxf"), summary, warnings)
    rec.update({"sheet": sname, "scale": "NTS", "levels": len(L_), "crossings": best[0], "keyedBy": "recipe" if keyed else "item",
                "byproductStreams": sorted({fl["stream"] for fl in flows + recycle if fl.get("kind") == "byproduct"}),
                "byproductItems": sorted({fl["item"] for fl in flows + recycle if fl.get("kind") == "byproduct"}),
                "recycle": [f"{fl['stream']} {fl['item']} {fl['from']} -> {fl['to']}" for fl in recycle]})
    summary["pfd"] = {k_: rec[k_] for k_ in ("keyedBy", "byproductStreams", "byproductItems", "recycle", "levels")}
    render(doc, sh.box(), (swd, sht), os.path.join(outdir, "pfd.png"))
    summary["files"] += ["pfd.dxf", "pfd.png"]


def tier_of(rate):
    for cap, name in [(60, "Mk1"), (120, "Mk2"), (270, "Mk3"), (480, "Mk4"), (780, "Mk5"), (1200, "Mk6")]:
        if rate <= cap + 1e-6:
            return name
    return "Mk6+"


# ======================================================================== 3D model
FACES = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
MAT = {"slab": "#9ea3a8", "roof": "#7d8287", "concrete": "#c9cbce", "window": "#8fc1e3", "band": "#6c7178", "door": "#b06d1b",
       "column": "#5f6368", "stair": "#7e57c2", "landing": "#9575cd", "lift": "#455a64", "node": "#37474f", "riser": "#c2185b", "pole": "#d49a00",
       "rail": "#5d4037", "fluid_node": "#0d47a1"}


def box(x0, y0, z0, x1, y1, z1):
    return [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]


def obox(cx, cy, z0, w, l, h, yaw):
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    pts = [(-w / 2, -l / 2), (w / 2, -l / 2), (w / 2, l / 2), (-w / 2, l / 2)]
    xy = [(cx + x * c - y * s, cy + x * s + y * c) for x, y in pts]
    return [(x, y, z0) for x, y in xy] + [(x, y, z0 + h) for x, y in xy]


def seg_box(p, q, w=1.0, t=0.3):
    (x0, y0, z0), (x1, y1, z1) = p, q
    if abs(z1 - z0) > 1e-6 and abs(x1 - x0) < 1e-6 and abs(y1 - y0) < 1e-6:
        return box(x0 - w / 2, y0 - w / 2, min(z0, z1), x0 + w / 2, y0 + w / 2, max(z0, z1))
    if abs(y1 - y0) < 1e-6:
        return box(min(x0, x1), y0 - w / 2, min(z0, z1) - t / 2, max(x0, x1), y0 + w / 2, max(z0, z1) + t / 2)
    if abs(x1 - x0) < 1e-6:
        return box(x0 - w / 2, min(y0, y1), min(z0, z1) - t / 2, x0 + w / 2, max(y0, y1), max(z0, z1) + t / 2)
    return box(min(x0, x1), min(y0, y1), min(z0, z1) - t / 2, max(x0, x1), max(y0, y1), max(z0, z1) + t / 2)


def model_elements(ctx):
    """Every element as a box (8 vertices) in building coordinates, real z = ffl + local z."""
    lay = ctx.lay
    L, W = ctx.L, ctx.W
    els = []

    def add(name, layer, mat, rgb, verts, floor):
        els.append({"name": name, "layer": layer, "mat": mat, "rgb": rgb, "v": verts, "floor": floor})

    floors = lay["floors"]
    for fi, f in enumerate(floors):
        z, fid = f["ffl"], f["id"]
        add(f"{fid}-SLAB", "A-FLOR", "slab", MAT["slab"], box(0, 0, z - 1, L, W, z), fi)
        runs = defaultdict(list)
        for wl in f["walls"]:
            runs[(wl["side"], wl.get("fixed"), wl["z0"], wl["z1"], wl["kind"])].append((wl["a0"], wl["a1"]))
        for (side, fixed, z0, z1, kind), spans in sorted(runs.items(), key=lambda kv: (kv[0][0], kv[0][1] if kv[0][1] is not None else -1) + kv[0][2:]):
            if kind == "opening":
                continue
            spans.sort()
            merged = [list(spans[0])]
            for a0, a1 in spans[1:]:
                if abs(a0 - merged[-1][1]) < 1e-6:
                    merged[-1][1] = a1
                else:
                    merged.append([a0, a1])
            for a0, a1 in merged:
                if side in "SN":
                    fx = fixed if fixed is not None else (0.0 if side == "S" else W)
                    v = box(a0, fx - WALL_T / 2, z + z0, a1, fx + WALL_T / 2, z + z1)
                else:
                    fx = fixed if fixed is not None else (0.0 if side == "W" else L)   # step walls stand inside the block
                    v = box(fx - WALL_T / 2, a0, z + z0, fx + WALL_T / 2, a1, z + z1)
                layer = {"window": "A-GLAZ", "door": "A-DOOR"}.get(kind, "A-WALL")
                add(f"{fid}-WALL-{side}{fx:g}-{kind}-{a0:g}-{z0:g}", layer, kind if kind in MAT else "concrete", MAT.get(kind, MAT["concrete"]), v, fi)
        for c in f["columns"]:
            add(f"{fid}-COL-{c['x']:g}-{c['y']:g}", "A-COLS", "column", MAT["column"], box(c["x"] - 0.35, c["y"] - 0.35, z, c["x"] + 0.35, c["y"] + 0.35, z + f["height"] - 1), fi)
        for m in f["machines"]:
            col = ctx.mcol.get(m["machine"], "#888888")
            add(m["tag"], "M-EQPM", "machine_" + m["machine"].lower().replace(" ", "_"), col, obox(m["x"], m["y"], z, m["w"], m["l"], m["h"], m.get("yaw", 0)), fi)
        for b in f["belts"]:
            col = ctx.scol.get(b["stream"], "#1f77b4")
            for i, (p, q) in enumerate(zip(b["points"], b["points"][1:])):
                if max(abs(p[j] - q[j]) for j in range(3)) < 1e-6:
                    continue
                add(f"{b['id']}~{i}", "M-CONV-OVHD", "belt_" + b["stream"].lower(), col, seg_box((p[0], p[1], z + p[2]), (q[0], q[1], z + q[2])), fi)
        for i, lf in enumerate(f["lifts"]):
            add(f"{fid}-LIFT-{lf.get('machine', '')}-{lf['kind']}-{lf.get('port', i)}", "M-CONV-LIFT", "lift", MAT["lift"],
                box(lf["x"] - 0.8, lf["y"] - 0.8, z + lf["z0"], lf["x"] + 0.8, lf["y"] + 0.8, z + lf["z1"]), fi)
        for i, nd in enumerate(f["nodes"]):
            add(f"{fid}-{nd['kind'].upper()}-{i + 1:03d}", "M-CONV-NODE", "node", MAT["node"],
                box(nd["x"] - 0.8, nd["y"] - 0.8, z + nd["z"] - 0.5, nd["x"] + 0.8, nd["y"] + 0.8, z + nd["z"] + 0.5), fi)
        for rz in f["risers"]:
            add(f"{fid}-RISER-{rz['stream']}", "M-CONV-RISR", "riser", ctx.scol.get(rz["stream"], MAT["riser"]),
                box(rz["x"] - 0.8, rz["y"] - 0.8, z + min(rz["z0"], rz["z1"]), rz["x"] + 0.8, rz["y"] + 0.8, z + max(rz["z0"], rz["z1"])), fi)
        for p in f["power"]["poles"]:
            add(p["id"], "E-POWR", "pole", MAT["pole"], box(p["x"] - 0.2, p["y"] - 0.2, z, p["x"] + 0.2, p["y"] + 0.2, z + 4.0), fi)
        for p_ in f["pipes"]:
            lyr = pipe_layer(p_.get("fluid"))
            pts = [(q[0], q[1], q[2] if len(q) > 2 else 1.75) for q in p_["points"]]
            for i, (a, b) in enumerate(zip(pts, pts[1:])):
                if max(abs(a[j] - b[j]) for j in range(3)) > 1e-6:
                    add(f"{p_['id']}~{i}", lyr, "pipe_" + re.sub(r"\W+", "_", (p_.get("fluid") or "fluid").lower()), LAYERS[lyr][0],
                        seg_box((a[0], a[1], z + a[2]), (b[0], b[1], z + b[2]), w=0.9, t=0.9), fi)
        for nd, tag in zip(f["fluidNodes"], fluid_tags(f)):
            r, hh = (4.0, 15.0) if nd.get("kind") == "buffer" else (1.0, 2.0)
            z0 = z + (nd.get("z", 0.0) if nd.get("kind") == "buffer" else nd.get("z", 1.75) - 1.0)
            add(f"{fid}-{tag}", "P-PIPE-EQPM", "fluid_node", MAT["fluid_node"], box(nd["x"] - r, nd["y"] - r, z0, nd["x"] + r, nd["y"] + r, z0 + hh), fi)
        for r_ in f["rails"]:
            pts = [(q[0], q[1], q[2] if len(q) > 2 else 0.0) for q in r_["points"]]
            for i, (a, b) in enumerate(zip(pts, pts[1:])):
                if max(abs(a[j] - b[j]) for j in range(3)) > 1e-6:
                    add(f"{r_['id']}~{i}", "C-RAIL-TRAK", "rail", MAT["rail"], seg_box((a[0], a[1], z + a[2] + 0.15), (b[0], b[1], z + b[2] + 0.15), w=3.0, t=0.3), fi)
    roof = lay["building"].get("height", floors[-1]["ffl"] + floors[-1]["height"])
    rf = [t for t in lay.get("tiles", []) if t.get("floor") == "RF" and t.get("row") != "ST"]
    if rf and len({t["ffl"] for t in rf}) > 1:   # stepped roof (process blocks): one slab per roof tile at its own height
        for t in rf:
            add(f"RF-SLAB-{t['id']}", "A-FLOR", "roof", MAT["roof"], box(t["x0"], t["y0"], t["ffl"] - 1, t["x1"], t["y1"], t["ffl"]), len(floors))
    else:
        add("RF-SLAB", "A-FLOR", "roof", MAT["roof"], box(0, 0, roof - 1, L, W, roof), len(floors))
    st = lay["stair"]
    for i, fl in enumerate(st["flights"]):
        t = 0.3
        x0, x1, ya, yb, z0, z1 = fl["x0"], fl["x1"], fl["yFrom"], fl["yTo"], fl["z0"], fl["z1"]
        v = [(x0, ya, z0 - t), (x1, ya, z0 - t), (x1, yb, z1 - t), (x0, yb, z1 - t), (x0, ya, z0), (x1, ya, z0), (x1, yb, z1), (x0, yb, z1)]
        fi = next((j for j, f in enumerate(floors) if f["id"] == fl.get("floor")), 0)
        add(f"STAIR-FLIGHT-{i + 1:02d}", "A-FLOR-STRS", "stair", MAT["stair"], v, fi)
    for i, ld in enumerate(st["landings"]):
        fi = max([j for j, f in enumerate(floors) if f["ffl"] <= ld["z"] + 1e-6] or [0])
        add(f"STAIR-LANDING-{i + 1:02d}", "A-FLOR-STRS", "landing", MAT["landing"], box(ld["x0"], ld["y0"], ld["z"] - 0.3, ld["x1"], ld["y1"], ld["z"]),
            fi if ld["z"] < roof - 1e-6 else len(floors))
    return els


def model_3d(ctx, outdir, summary, warnings):
    els = model_elements(ctx)
    doc = new_doc(1.0)
    msp = doc.modelspace()
    for e in els:
        v = e["v"]
        attrs = {"layer": e["layer"], **ca(e["rgb"])}
        for fc in FACES:
            msp.add_3dface([v[i] for i in fc], dxfattribs=attrs)
    hd = doc.header
    hd["$EXTMIN"], hd["$EXTMAX"] = (min(p[0] for e in els for p in e["v"]), min(p[1] for e in els for p in e["v"]), 0), \
        (max(p[0] for e in els for p in e["v"]), max(p[1] for e in els for p in e["v"]), max(p[2] for e in els for p in e["v"]))
    rec = save_dxf(doc, os.path.join(outdir, "model-3d.dxf"), summary, warnings)
    rec.update({"elements": len(els), "entity": "3DFACE (6 per box)"})
    # OBJ + MTL
    mats = {}
    for e in els:
        mats.setdefault(e["mat"], e["rgb"])
    with open(os.path.join(outdir, "model.mtl"), "w") as fh:
        fh.write(f"# materials for model.obj ({ctx.code})\n")
        for name, rgb in sorted(mats.items()):
            r, g, b = (c / 255 for c in hx(rgb))
            d = 0.4 if name == "window" else 1.0
            fh.write(f"newmtl {name}\nKd {r:.4f} {g:.4f} {b:.4f}\nKa 0 0 0\nKs 0.05 0.05 0.05\nd {d}\nillum 2\n\n")
    with open(os.path.join(outdir, "model.obj"), "w") as fh:
        fh.write(f"# {ctx.lay['meta'].get('project', '')} — assembled building, metres, Z up (Blender: import with Up = Z, Forward = Y)\n")
        fh.write("mtllib model.mtl\n")
        n = 0
        for e in els:
            fh.write(f"o {e['name']}\ng {e['layer']}\nusemtl {e['mat']}\n")
            for x, y, z in e["v"]:
                fh.write(f"v {x:.3f} {y:.3f} {z:.3f}\n")
            for fc in FACES:
                fh.write("f " + " ".join(str(n + i + 1) for i in fc) + "\n")
            n += 8
    summary["files"] += ["model-3d.dxf", "model.obj", "model.mtl"]
    model_png(ctx, els, os.path.join(outdir, "model-3d.png"))
    summary["files"].append("model-3d.png")


LIGHT = (0.35, -0.55, 0.75)


def _shade(face, rgb, alpha=1.0):
    (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = face[0], face[1], face[2]
    ux, uy, uz = x1 - x0, y1 - y0, z1 - z0
    vx, vy, vz = x2 - x0, y2 - y0, z2 - z0
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    n = math.sqrt(nx * nx + ny * ny + nz * nz) or 1
    d = abs(nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2]) / n
    kk = 0.55 + 0.45 * d
    return tuple(min(1, ch * kk) for ch in rgb) + (alpha,)


def model_png(ctx, els, path):
    lay = ctx.lay
    floors = lay["floors"]
    L, W = ctx.L, ctx.W
    roof = lay["building"].get("height", 0)
    gap = max(24.0, 0.42 * W)
    fig = plt.figure(figsize=(2400 / 120, 1500 / 120), dpi=120)
    fig.suptitle(f"{lay['meta'].get('project', '')} — {lay['meta'].get('title', '')}: 3D model ({len(floors)} floor{'s' if len(floors) != 1 else ''}, {L:.0f} × {W:.0f} × {roof:.0f} m)"
                 + (f" — TYPICAL CELL × {ctx.cells}" if ctx.cells > 1 else ""),
                 fontsize=15, fontweight="bold", y=0.985)

    def faces_of(e, dz, skip_bottom=True, tile=None):
        v = [(x, y, z + dz) for x, y, z in e["v"]]
        out = []
        for i, fc in enumerate(FACES):
            if skip_bottom and i == 0:
                continue
            out.append([v[j] for j in fc])
        return out

    def slab_tiles(z, a=1.0, col="#b8bcc0"):
        polys = []
        for i in range(int(math.ceil(L / 8))):
            for j in range(int(math.ceil(W / 8))):
                x0, y0 = i * 8, j * 8
                polys.append(([(x0, y0, z), (min(x0 + 8, L), y0, z), (min(x0 + 8, L), min(y0 + 8, W), z), (x0, min(y0 + 8, W), z)], col, a))
        return polys

    # -- exploded
    ax = fig.add_axes([0.04, 0.0, 0.52, 0.93], projection="3d")
    polys, cols = [], []
    for fi, f in enumerate(floors):
        dz = fi * gap
        for p, c, a in slab_tiles(f["ffl"] + dz):
            polys.append(p)
            cols.append(_shade(p, matplotlib.colors.to_rgb(c), a))
        for x0, x1 in ((0, L),):
            for yy in (0, W):
                pass
    for e in els:
        fi = e["floor"]
        if fi >= len(floors) or e["layer"] in ("A-WALL", "A-GLAZ", "A-DOOR", "A-FLOR", "A-COLS"):
            continue
        dz = fi * gap
        v = e["v"]
        if e["layer"] == "M-CONV-RISR":
            zmin = min(p[2] for p in v)
            zmax = max(p[2] for p in v) + gap
            v = [(x, y, zmin + dz if z <= zmin + 1e-6 else zmax + dz) for x, y, z in v]
            ee = dict(e, v=v)
            fl = faces_of(ee, 0)
        else:
            fl = faces_of(e, dz)
        rgb = matplotlib.colors.to_rgb(e["rgb"])
        for p in fl:
            polys.append(p)
            cols.append(_shade(p, rgb))
    ax.add_collection3d(Poly3DCollection(polys, facecolors=cols, edgecolor=(0, 0, 0, 0.18), linewidths=0.15))
    ztop = floors[-1]["ffl"] + (len(floors) - 1) * gap + floors[-1]["height"]
    for fi, f in enumerate(floors):
        zz = f["ffl"] + fi * gap
        ax.text(-6, W + 6, zz, f"{f['id']}  {f['name']}\nFFL +{f['ffl']:.0f} m · {len(f['machines'])} machines", fontsize=11, fontweight="bold",
                ha="right", va="center", color=shade_hex(FLOOR_COL[fi % len(FLOOR_COL)], 0.8), zdir=None)
    ax.set_xlim(-10, L + 2)
    ax.set_ylim(-2, W + 2)
    ax.set_zlim(-1, ztop)
    ax.set_box_aspect((L + 12, W + 4, ztop + 1), zoom=0.98)
    ax.view_init(elev=30, azim=-122)
    ax.set_axis_off()
    fig.text(0.27, 0.935, f"EXPLODED AXONOMETRIC from south-west: floors separated by +{gap:.0f} m, walls omitted; risers (stream colour) span the gaps",
             ha="center", fontsize=11)
    # -- assembled exterior
    ax2 = fig.add_axes([0.53, 0.06, 0.47, 0.84], projection="3d")
    polys, cols = [], []
    for f in floors:   # slab edges, so the floor lines read on the facade
        z = f["ffl"]
        for v in (box(0, -0.3, z - 1, L, 0, z), box(-0.3, 0, z - 1, 0, W, z), box(0, W, z - 1, L, W + 0.3, z), box(L, 0, z - 1, L + 0.3, W, z)):
            for p in faces_of({"v": v}, 0):
                polys.append(p)
                cols.append(_shade(p, matplotlib.colors.to_rgb("#8a8f94")))
    for e in els:
        if e["layer"] not in ("A-WALL", "A-GLAZ", "A-DOOR", "A-FLOR-STRS", "M-CONV-OVHD") or (e["layer"] == "M-CONV-OVHD" and not ("INTAKE" in e["name"] or "DISPATCH" in e["name"])):
            if e["name"] != "RF-SLAB":
                continue
        if e["name"] == "RF-SLAB":
            for p, c, a in slab_tiles(roof, 1.0, MAT["roof"]):
                polys.append(p)
                cols.append(_shade(p, matplotlib.colors.to_rgb(c), a))
            continue
        rgb = matplotlib.colors.to_rgb(e["rgb"])
        alpha = 0.55 if e["mat"] == "window" else 1.0
        # split long wall runs into 8 m panels so the painter's sort behaves
        v = e["v"]
        xs, ys = sorted({p[0] for p in v}), sorted({p[1] for p in v})
        if e["layer"].startswith("A-") and e["layer"] != "A-FLOR-STRS" and (xs[-1] - xs[0] > 8.1 or ys[-1] - ys[0] > 8.1):
            zs = sorted({p[2] for p in v})
            if xs[-1] - xs[0] > ys[-1] - ys[0]:
                cuts = [xs[0] + 8 * i for i in range(int((xs[-1] - xs[0]) / 8 + 0.999))] + [xs[-1]]
                parts = [box(a, ys[0], zs[0], min(b, xs[-1]), ys[-1], zs[-1]) for a, b in zip(cuts, cuts[1:]) if b - a > 1e-6]
            else:
                cuts = [ys[0] + 8 * i for i in range(int((ys[-1] - ys[0]) / 8 + 0.999))] + [ys[-1]]
                parts = [box(xs[0], a, zs[0], xs[-1], min(b, ys[-1]), zs[-1]) for a, b in zip(cuts, cuts[1:]) if b - a > 1e-6]
        else:
            parts = [v]
        for pv in parts:
            for p in faces_of({"v": pv}, 0):
                polys.append(p)
                cols.append(_shade(p, rgb, alpha))
    ax2.add_collection3d(Poly3DCollection(polys, facecolors=cols, edgecolor=(0, 0, 0, 0.22), linewidths=0.2))
    ax2.set_xlim(-10, L + 2)
    ax2.set_ylim(-2, W + 2)
    ax2.set_zlim(0, roof + 1)
    ax2.set_box_aspect((L + 12, W + 4, roof + 1), zoom=1.0)
    ax2.view_init(elev=18, azim=-122)
    ax2.set_axis_off()
    fig.text(0.765, 0.935, "ASSEMBLED EXTERIOR from south-west: stair tower on the west wall, intake / dispatch on the south wall" if ctx.has_stair
             else f"ASSEMBLED EXTERIOR from south-west: {ctx.kind_title('').lower()}" + (", rails and pipes outside the slab" if any(f["rails"] for f in floors) else ""),
             ha="center", fontsize=11)
    fig.text(0.99, 0.01, "Concrete walls grey, glazing blue, bands dark grey, doors brown; machines by type; belts by stream"
             + ("; pipes by fluid, rails brown" if any(f["pipes"] or f["rails"] for f in floors) else "") + ". Metres, Z up.",
             ha="right", fontsize=9, color="#555555")
    fig.savefig(path, facecolor="white")
    plt.close(fig)


# ======================================================================== review page
def review_html(ctx, outdir, summary, review, gates):
    lay = ctx.lay
    m = lay["meta"]
    st = lay.get("stats", {})
    e = lambda v: "" if v is None else html.escape(str(v))  # noqa: E731
    parts = [f"""<!doctype html><html><head><meta charset="utf-8"><title>{e(m.get('project', ''))} — design review</title>
<style>body{{font:14px/1.45 -apple-system,Segoe UI,Arial,sans-serif;margin:0;color:#222;background:#f6f7f9}}
header{{background:#263238;color:#fff;padding:14px 24px}}header h1{{margin:0;font-size:20px}}header p{{margin:4px 0 0;color:#cfd8dc}}
main{{padding:18px 24px;max-width:1500px}}section{{background:#fff;border:1px solid #dde1e5;border-radius:6px;padding:14px 18px;margin:0 0 18px}}
h2{{font-size:16px;margin:0 0 10px}}table{{border-collapse:collapse;font-size:13px}}td,th{{border:1px solid #dde1e5;padding:3px 8px;text-align:left}}
th{{background:#eef1f4}}.ok{{color:#2e7d32;font-weight:600}}.bad{{color:#c62828;font-weight:600}}img{{max-width:100%;border:1px solid #ccc;background:#fff}}
.fig{{margin:0 0 22px}}.fig p{{margin:4px 0}}pre{{background:#f4f4f4;padding:10px;overflow:auto;font-size:12px}}nav a{{margin-right:12px}}</style></head><body>
<header><h1>{e(m.get('project', ''))} — {e(m.get('title', ''))}</h1><p>Rev {e(str(m.get('rev', 'A')))} · {e(ctx.date)} · {e(m.get('target') or ctx.kind_title(''))}
 {e(fmt(m['ratePerMin']) + '/min') if m.get('ratePerMin') else ''} · status FOR REVIEW · drawn by AI planner, checked by AI reviewer</p></header><main>"""]
    nav = [f'<a href="#ga-{f["id"]}">GA {f["id"]}</a>' for f in lay["floors"]] + ['<a href="#keyplan">Key plan</a>'] + (
        ['<a href="#pfd">PFD</a>'] if "pfd.png" in summary["files"] else []) + ['<a href="#model">3D</a>']
    parts.append(f"<section><nav>{' '.join(nav)}</nav></section>")
    b = st.get("building", {})
    parts.append("<section><h2>Summary</h2><table>")
    for kk, v in [("Building", f"{b.get('lengthM', ctx.L):.0f} × {b.get('widthM', ctx.W):.0f} × {b.get('heightM', 0):.0f} m, {b.get('floors', ctx.nF)} floors"),
                  ("Core / header", f"{b.get('coreM', '?')} m / {b.get('headerM', '?')} m ({b.get('headerColumns', '?')} header columns)"),
                  ("Streams", ", ".join(f"{k2}: {v2}" for k2, v2 in st.get("streams", {}).items())),
                  ("Elements", ", ".join(f"{k2}: {v2}" for k2, v2 in st.get("elements", {}).items())),
                  ("Tiles", f"{st.get('tiles', {}).get('count', '?')} {ctx.tile_word} ({ctx.tile_desc}); couplings {st.get('tiles', {}).get('couplings', {})}"),
                  ("Walkable", f"<span class='{'ok' if st.get('walkable') else 'bad'}'>{st.get('walkable')}</span>"),
                  ("Headroom", f"{st.get('headroomM', '?')} m under the lowest lane"),
                  ("Archetype", ctx.archetype + (" (E-W trunks + local headers)" if ctx.has_trunk else "")),
                  ("Site", f"TYPICAL CELL × {ctx.cells}, pitch {ctx.cell_pitch:.0f} m" if ctx.cells > 1 else "single cell"),
                  ("Row modules", (f"{len(ctx.modules)} distinct for {sum(m['uses'] for m in ctx.modules)} rows: "
                                   + ", ".join(f"{m['code']} ×{m['uses']}" for m in ctx.modules)) if ctx.modules else "n/a (layout has no stats.modules)"),
                  ("Products", ", ".join(f"{s_['id']} {s_['item']} {fmt(s_['rate'])}/min" for s_ in ctx.lay["streams"] if s_["kind"] == "product"))]:
        parts.append(f"<tr><th>{e(kk)}</th><td>{v if kk == 'Walkable' else e(str(v))}</td></tr>")
    if ctx.fkind != "production":
        pw = ctx.fac.get("power") or {}
        w_ = ctx.world or {}
        for kk, v in [("Facility", f"{ctx.fkind} {ctx.fid}" + (f" at world X {w_.get('x', 0):,.0f}, Y {w_.get('y', 0):,.0f}, Z {w_.get('z', 0):,.0f} m" if w_ else "")),
                      ("Power", f"produced {fmt(pw.get('producedMW') or 0)} MW, consumed {fmt(pw.get('consumedMW') or 0)} MW, export {fmt(pw.get('exportMW', 0))} MW"
                       if pw else "n/a"),
                      ("Ports", ", ".join(f"{p_['id']} {p_.get('dir', '')} {p_.get('mode', '')} {p_.get('item', '')} {fmt(p_.get('rate', 0))}"
                                          f"{rate_unit(p_.get('mode'), p_.get('item'))} → {p_.get('link', '')}" for p_ in ctx.ports) or "none"),
                      ("Storage bays", ", ".join(f"{b_.get('tag')} {b_.get('item')} {b_.get('bufferMin', '?')} min" for b_ in ctx.fac.get("storage") or []) or "none"),
                      ("Place by hand", ", ".join(f"{t_} ({r_})" for t_, r_ in sorted(ctx.hand.items())) or "none")]:
            parts.append(f"<tr><th>{e(kk)}</th><td>{e(str(v))}</td></tr>")
    parts.append("</table><h2 style='margin-top:14px'>Floors</h2><table><tr><th>Floor</th><th>Name</th><th>FFL</th><th>Height</th><th>Rows</th><th>Machines</th>"
                 "<th>MW</th><th>Utilisation</th><th>Walk</th></tr>")
    for s in st.get("floors", []):
        wk = s.get("walk", {})
        okk = not wk.get("unreachable")
        parts.append(f"<tr><td>{e(s.get('id', ''))}</td><td>{e(s.get('name', ''))}</td><td>+{s.get('ffl', 0):.0f}</td><td>{s.get('height', '')}</td>"
                     f"<td>{s.get('rows', '')}</td><td>{s.get('machines', '')}</td><td>{s.get('powerMW', '')}</td><td>{s.get('utilisation', 0) * 100:.1f}%</td><td class='{'ok' if okk else 'bad'}'>{wk.get('reachable')}/{wk.get('machines')}"
                     f" ({wk.get('freeFloorReachedPct')}% floor, max {wk.get('maxWalkM')} m)</td></tr>")
    parts.append("</table></section>")
    iss = lay.get("issues", [])
    parts.append("<section><h2>Layout issues</h2>" + ("<ul>" + "".join(f"<li class='bad'>{e(i)}</li>" for i in iss) + "</ul>" if iss else "<p class='ok'>None reported.</p>")
                 + (("<h2>CAD warnings</h2><ul>" + "".join(f"<li>{e(w)}</li>" for w in summary["warnings"]) + "</ul>") if summary["warnings"] else "") + "</section>")
    if gates is not None:
        parts.append("<section><h2>Gates (gates.json)</h2>" + render_json(gates) + "</section>")
    if review is not None:
        parts.append("<section><h2>Reviewer</h2>" + render_json(review) + "</section>")
    for f in lay["floors"]:
        n = f"ga-{f['id']}"
        d = summary["dxf"].get(n + ".dxf", {})
        parts.append(f"<section id='{n}' class='fig'><h2>GA plan {e(f['id'])} — {e(f['name'])}</h2><p><a href='{n}.dxf'>{n}.dxf</a> · <a href='{n}.svg'>SVG</a> · "
                     f"{e(d.get('sheet', ''))} {e(d.get('scale', ''))} · {d.get('total', 0)} entities · audit errors {d.get('audit', {}).get('errors', '?')}</p>"
                     f"<a href='{n}.png'><img src='{n}.png' alt='{n}'></a></section>")
    for n, t in (("keyplan", "Composite blueprint key plan" if ctx.designer else "Build section key plan (no blueprint designer: build by hand)"),
                 ("pfd", "Process flow diagram")):
        if n + ".png" not in summary["files"]:
            continue
        parts.append(f"<section id='{n}' class='fig'><h2>{t}</h2><p><a href='{n}.dxf'>{n}.dxf</a></p><a href='{n}.png'><img src='{n}.png' alt='{n}'></a></section>")
    parts.append("<section id='model' class='fig'><h2>3D model</h2><p><a href='model-3d.dxf'>model-3d.dxf</a> (3DFACE) · <a href='model.obj'>model.obj</a> + "
                 "<a href='model.mtl'>model.mtl</a></p><a href='model-3d.png'><img src='model-3d.png' alt='3D'></a></section>")
    parts.append("<section><h2>Viewing the DXFs</h2><p>LibreCAD / QCAD: set the background to white (the zone fills are pale); layers follow AIA/NCS names and can be "
                 "toggled. FreeCAD: open model-3d.dxf or import model.obj for the 3D model.</p></section></main></body></html>")
    with open(os.path.join(outdir, "review.html"), "w") as fh:
        fh.write("\n".join(parts))
    summary["files"].append("review.html")


def render_json(obj):
    e = lambda v: "" if v is None else html.escape(str(v))  # noqa: E731
    if isinstance(obj, dict):
        rows = []
        for kk, v in obj.items():
            cls = ""
            if isinstance(v, bool):
                cls = "ok" if v else "bad"
            if isinstance(v, (dict, list)) and v:
                rows.append(f"<tr><th>{e(str(kk))}</th><td>{render_json(v)}</td></tr>")
            else:
                rows.append(f"<tr><th>{e(str(kk))}</th><td class='{cls}'>{e(str(v))}</td></tr>")
        return "<table>" + "".join(rows) + "</table>"
    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj):
            keys = []
            for x in obj:
                for kk in x:
                    if kk not in keys:
                        keys.append(kk)
            head = "".join(f"<th>{e(str(kk))}</th>" for kk in keys)
            body = ""
            for x in obj:
                cells = ""
                for kk in keys:
                    v = x.get(kk, "")
                    cls = ("ok" if v else "bad") if isinstance(v, bool) else ("ok" if str(v).lower() in ("pass", "ok") else "bad" if str(v).lower() in ("fail", "error") else "")
                    cells += f"<td class='{cls}'>{e(json.dumps(v) if isinstance(v, (dict, list)) else str(v))}</td>"
                body += f"<tr>{cells}</tr>"
            return f"<table><tr>{head}</tr>{body}</table>"
        return "<ul>" + "".join(f"<li>{render_json(x) if isinstance(x, (dict, list)) else e(str(x))}</li>" for x in obj) + "</ul>"
    return f"<pre>{e(json.dumps(obj, indent=1))}</pre>"


# ======================================================================== main
# ======================================================================== regional site plan (masterplan.json, docs/12 section 4)
SITE_SCALES = [500, 750, 1000, 1250, 1500, 2000, 2500, 3000, 4000, 5000, 7500, 10000, 15000, 20000, 25000, 50000]
ITEM_COL = {"Iron Ore": "#a0522d", "Copper Ore": "#e07b39", "Limestone": "#bfae84", "Coal": "#3d3d3d", "Caterium Ore": "#d4a017",
            "Raw Quartz": "#e75480", "Sulfur": "#c9b800", "Crude Oil": "#5b2c6f", "Bauxite": "#b5651d", "Uranium": "#43a047",
            "Nitrogen Gas": "#64b5f6", "SAM": "#7e57c2", "SAM Ore": "#7e57c2", "Water": "#1565c0"}
SITE_COL = {"storage": "#3f51b5", "outpost": "#8d6e63", "power": "#c0392b", "production": "#2e7d32", "station": "#ef6c00"}
PURITY = {"pure": "P", "normal": "N", "impure": "I"}
LINK_STYLE = {"belt": ("#1f77b4", "Continuous", 50), "pipe": ("#1565c0", "Continuous", 25), "train": ("#4e342e", "Continuous", 70),
              "truck": ("#ef6c00", "CENTER", 50), "drone": ("#7b1fa2", "DOTS", 35), "power": ("#d49a00", "PHANTOM", 35)}


def item_col(item, i=0):
    return ITEM_COL.get(item) or STREAM_PAL[(sum(map(ord, item or "?")) + i) % len(STREAM_PAL)]


def short_node(nid):
    """Save actor names to short tags for labels: BP_ResourceNode80 -> RN-80, BP_FrackingSatellite_C_UAID_12 -> FS-12; others unchanged."""
    m = re.fullmatch(r"BP_([A-Z][A-Za-z]*?)_?(?:C_)?(?:UAID_)?(\d+)", nid or "")
    if not m:
        return nid or ""
    return f"{''.join(c for c in m.group(1) if c.isupper()) or m.group(1)[:2].upper()}-{int(m.group(2))}"


def join_ids(ids):
    """RN-80, RN-81, RN-82 -> RN-80/81/82 (common prefix up to the last '-')."""
    if len(ids) < 2:
        return "".join(ids)
    pre = os.path.commonprefix(ids)
    pre = pre[:pre.rfind("-") + 1] if "-" in pre else ""
    return pre + "/".join(i[len(pre):] for i in ids)


def site_item(s):
    return s.get("item") or next(iter(s.get("items") or {}), None)


def site_flow(s):
    """What an outpost ships: 'Iron Ore 600/min' (item / rate, or the items dict)."""
    if s.get("item"):
        return f"{s['item']} {fmt(s.get('rate', 0))}/min"
    return ", ".join(f"{k_} {fmt(v.get('out', 0) if isinstance(v, dict) else v)}/min" for k_, v in (s.get("items") or {}).items())


def hub_sub(s):
    it = s.get("items") or {}
    dl = [f"{k_} {fmt(v['deliver'])}/min" for k_, v in it.items() if isinstance(v, dict) and v.get("deliver")]
    return f"{len(it)} items" + (f" · delivers {', '.join(dl)}" if dl else "")


def link_units(ln):
    """'1xMk3 belt', '2 × Mk2 belt', '1 truck', '1 train × 2 cars' ..."""
    mode, n, tier, trip = ln.get("mode", "?"), ln.get("units") or 1, ln.get("tier"), ln.get("trip") or {}
    if mode in ("belt", "pipe"):
        if tier and "x" in str(tier):               # masterplan tier strings already carry the count: "4xMk1+1xMk3"
            return f"{tier} {mode}"
        return f"{n} × {tier + ' ' if tier else ''}{mode}"
    v = trip.get("vehicles") or n
    if mode == "train":
        return f"{v} train{'s' if v != 1 else ''}" + (f" × {trip['cars']} cars" if trip.get("cars") else "")
    return f"{v} {mode}{'s' if v != 1 else ''}"


def link_cap(ln):
    """Capacity in items/min, trains/hour for track, or slots/min for freight services."""
    capacity = ln.get("capacity")
    if isinstance(capacity, dict):
        trains = capacity.get("trainsPerHour")
        if trains is not None:
            return f"{fmt(trains)} tr/h"
    elif capacity is not None:
        return fmt(capacity)
    if ln.get("capacitySlotsPerMin") is not None:
        return f"{ln['capacitySlotsPerMin']:.1f} sl"
    return ""


def link_items(ln):
    return ", ".join(f"{it['item']} {fmt(it.get('rate', 0))}" for it in ln.get("items", []))


def place_stack(cv, lines, cands, layer, ignore=(), force=True, pad=None):
    """Stacked label (lines of (text, h, style, colour)) at the first free candidate (x, ytop, 'L'|'C'|'R'). Returns True if placed."""
    def boxes(x, y, al):
        out, yy = [], y
        for t, h, st, _ in lines:
            out.append((t, x, yy, h, st, tbox(t, x, yy, h, "T" + al, st)))
            yy -= 1.45 * h
        return out

    pd = pad if pad is not None else 0.25 * lines[0][1]
    for soft in (True, False):
        for x, y, al in cands:
            bs = boxes(x, y, al)
            if not any(cv.hit(grow(b[5], pd), soft, ignore) for b in bs):
                for (t, x_, y_, h, st, _), (_, _, _, col) in zip(bs, lines):
                    cv.text(t, x_, y_, h, layer, "T" + al, st, color=col)
                return True
    if force and cands:
        cv.overlaps += 1
        for (t, x_, y_, h, st, _), (_, _, _, col) in zip(boxes(*cands[0]), lines):
            cv.text(t, x_, y_, h, layer, "T" + cands[0][2], st, color=col)
    return False


def site_footprints(src, sites):
    """Slab rectangles in drawing coords (x east, y north = -world Y). Source: siteplan.json next to masterplan.json (world x0..x1,
    y0..y1, game y south), else the facility models (facilities/<id>/ or production/<id>/layout.json) with meta.facility.origin
    (world position of the slab SW corner) and building length x width. Sites with neither get no footprint (symbol only)."""
    out = {}
    base_ = os.path.dirname(os.path.abspath(src))
    sp = os.path.join(base_, "siteplan.json")
    if os.path.exists(sp):
        try:
            for r in json.load(open(sp)).get("sites") or []:
                if all(k_ in r for k_ in ("x0", "x1", "y0", "y1")):
                    out[r["id"]] = {"box": (float(r["x0"]), -float(r["y1"]), float(r["x1"]), -float(r["y0"])),
                                    "size": (float(r.get("L", r["x1"] - r["x0"])), float(r.get("W", r["y1"] - r["y0"]))), "anchor": "siteplan.json",
                                    "model": "siteplan.json"}
        except (OSError, ValueError, TypeError, AttributeError):
            out = {}
    for s in sites:
        if s["id"] in out:
            continue
        for sub in ("facilities", "production"):
            fp = os.path.join(base_, sub, s["id"], "layout.json")
            if not os.path.exists(fp):
                continue
            try:
                lay = json.load(open(fp))
                L_, W_ = float(lay["building"]["length"]), float(lay["building"]["width"])
            except (OSError, ValueError, KeyError, TypeError):
                break
            mf = (lay.get("meta") or {}).get("facility") or {}
            org = mf.get("origin") or (lay.get("facility") or {}).get("origin") or {}
            if "worldX" in org:
                ox_, oy_ = float(org["worldX"]), float(org["worldY"])
                out[s["id"]] = {"box": (ox_, -oy_, ox_ + L_, -oy_ + W_), "size": (L_, W_), "anchor": "origin", "model": os.path.relpath(fp, base_)}
            break
    return out


def siteplan_gates(src):
    sp = os.path.join(os.path.dirname(os.path.abspath(src)), "siteplan.json")
    try:
        d = json.load(open(sp)) if os.path.exists(sp) else {}
    except (OSError, ValueError):
        d = {}
    return d.get("gates") or {}, d.get("clearanceM")


def link_load(ln):
    """(level, text) for a link's utilisation: "over" (red) for a vehicle link above 90 % or a belt / pipe above 100 %,
    "full" (amber) for a belt / pipe at 90-100 % (legal under G0), None otherwise."""
    u = ln.get("utilisation")
    if u is None:
        return None, ""
    if ln.get("mode", "belt") in ("belt", "pipe"):
        if u > 1.0 + 1e-9:
            return "over", "OVER 100 %"
        if u > 0.9 + 1e-9:
            return "full", "NEAR FULL"
        return None, ""
    return ("over", "OVER 90 %") if u > 0.9 + 1e-9 else (None, "")


LOAD_COL = {"over": "#c62828", "full": "#b26a00"}


def hub_cluster(mp, fps=None):
    """Detail window (drawing coords, north up) around a cluster of 4+ sites that sits in a small part of the base; None if there is none.
    Tries a tight cluster first (sites within 0.2 E of the densest site, window <= 0.45 E), then a looser one (single linkage from
    the hub at 0.25 E, window <= 0.7 E, i.e. the detail still enlarges the hub area ~1.4x)."""
    sites = mp.get("sites") or []
    fps = fps or {}
    pts = [(float(s["x"]), -float(s["y"]), s["id"]) for s in sites]
    allp = pts + [(float(n["x"]), -float(n["y"]), "") for s in sites for n in s.get("nodes") or []]
    if len(pts) < 5:
        return None
    E = max(max(p[0] for p in allp) - min(p[0] for p in allp), max(p[1] for p in allp) - min(p[1] for p in allp), 1.0)
    sx = {s["id"]: s for s in sites}

    def window(mem):
        x0, x1 = min(p[0] for p in mem), max(p[0] for p in mem)
        y0, y1 = min(p[1] for p in mem), max(p[1] for p in mem)
        for p in mem:                                     # site footprints
            s = sx[p[2]]
            if p[2] in fps:
                b_ = fps[p[2]]["box"]
                x0, y0, x1, y1 = min(x0, b_[0]), min(y0, b_[1]), max(x1, b_[2]), max(y1, b_[3])
            x0, x1 = min(x0, p[0] - s.get("w", 0) / 2), max(x1, p[0] + s.get("w", 0) / 2)
            y0, y1 = min(y0, p[1] - s.get("l", 0) / 2), max(y1, p[1] + s.get("l", 0) / 2)
        return x0, y0, x1, y1

    r = 0.2 * E                                           # 1: tight box cluster
    best = max(pts, key=lambda c: (sum(1 for p in pts if max(abs(p[0] - c[0]), abs(p[1] - c[1])) <= r), c[2] == "HUB", c[2]))
    mem = [p for p in pts if max(abs(p[0] - best[0]), abs(p[1] - best[1])) <= r]
    if 4 <= len(mem) < len(pts):
        x0, y0, x1, y1 = window(mem)
        if max(x1 - x0, y1 - y0) <= 0.45 * E:
            g = max(60.0, 0.12 * max(x1 - x0, y1 - y0))
            return (x0 - g, y0 - g, x1 + g, y1 + g), [p[2] for p in mem]
    t = 0.25 * E                                          # 2: single linkage from the hub (or the densest site)
    seed = next((p for p in pts if p[2] == "HUB"), None) or best
    mem, rest, grew = [seed], [p for p in pts if p is not seed], True
    while grew:
        grew = False
        for p in list(rest):
            if any(math.hypot(p[0] - q[0], p[1] - q[1]) <= t for q in mem):
                mem.append(p); rest.remove(p); grew = True
    if len(mem) < 4 or len(mem) == len(pts):
        return None
    x0, y0, x1, y1 = window(mem)
    g = max(60.0, 0.12 * max(x1 - x0, y1 - y0))
    if max(x1 - x0, y1 - y0) + 2 * g > 0.7 * E:
        return None
    return (x0 - g, y0 - g, x1 + g, y1 + g), [p[2] for p in mem]


def site_plan(mp, src, outdir, date, summary, warnings, view=None, detail=None, sheet=(1, 1), base="site-plan", size=None, fps=None):
    """Regional site plan of the base in world metres (north up: drawing Y = -world Y).
    view: drawing-coordinate window for a detail sheet (links are cut at the frame with TO / FROM notes);
    detail: window drawn as DETAIL A on the overview (labels inside it are shortened to ids); size: sheet name to use (the detail matches the overview)."""
    sites = mp.get("sites") or []
    links = mp.get("links") or []
    sid = {s["id"]: s for s in sites}
    W2D = lambda x, y: (float(x), -float(y))  # noqa: E731
    used = {}
    for s in sites:
        for nd in s.get("nodes") or []:
            used[nd.get("id") or f"{s['id']}-{len(used)}"] = dict(nd, site=s["id"])
    others = [nd for nd in mp.get("nodes") or [] if nd.get("id") not in used]
    pts = [W2D(s["x"], s["y"]) for s in sites] + [W2D(n["x"], n["y"]) for n in list(used.values()) + others]
    for ln in links:
        pts += [W2D(p[0], p[1]) for p in ln.get("points") or []]
    for s in sites:
        if (s.get("water") or {}).get("site"):
            pts.append(W2D(*s["water"]["site"][:2]))
    fps = fps or {}
    for f_ in fps.values():
        pts += [f_["box"][:2], f_["box"][2:]]
    if not pts:
        pts = [(0.0, 0.0)]
    ex0, ex1 = min(p[0] for p in pts), max(p[0] for p in pts)
    anchor = lambda s: (((fps[s["id"]]["box"][0] + fps[s["id"]]["box"][2]) / 2, (fps[s["id"]]["box"][1] + fps[s["id"]]["box"][3]) / 2)  # noqa: E731
                        if s["id"] in fps else W2D(s["x"], s["y"]))
    overl = []                       # footprint overlaps between sites (drawing coords)
    ids_ = sorted(fps)
    for i, a_ in enumerate(ids_):
        for b_ in ids_[i + 1:]:
            A, B = fps[a_]["box"], fps[b_]["box"]
            ix0, iy0, ix1, iy1 = max(A[0], B[0]), max(A[1], B[1]), min(A[2], B[2]), min(A[3], B[3])
            if ix1 - ix0 > 0.5 and iy1 - iy0 > 0.5:
                overl.append((a_, b_, (ix0, iy0, ix1, iy1)))
    ey0, ey1 = min(p[1] for p in pts), max(p[1] for p in pts)
    if view:
        ex0, ey0, ex1, ey1 = view
    shorten = any(short_node(n) != n for n in used.keys() | {o.get("id", "") for o in others})
    # ---- panel content (sizes decide the sheet)
    pw = mp.get("power") or {}
    prow = []
    for s in sites:
        if s.get("kind") == "power":
            g = (s.get("generator") or "").replace("Build_Generator", "").replace("_C", "")
            fuel = (f", {s['fuel']}" + (f" {fmt(s['fuelPerMin'])}/min" if s.get("fuelPerMin") else "")) if s.get("fuel") else ""
            prow.append([f"{s['id']} supply", f"{s.get('count', '?')} × {g or 'generator'}{' generator' if g else ''}{fuel}",
                         f"+{fmt(s.get('producedMW', 0))}"])
    for k_, v in sorted((pw.get("demandMW") or {}).items(), key=lambda kv: (-kv[1], kv[0])):
        prow.append([k_, sid.get(k_, {}).get("kind", "link" if k_.startswith("L-") else ""), f"-{fmt(v)}"])
    tot_d, sup = pw.get("totalDemandMW"), pw.get("supplyMW")
    marg = pw.get("marginPct")
    prow += [["TOTAL DEMAND", "", f"-{fmt(tot_d or 0)}"], ["SUPPLY", "", f"+{fmt(sup or 0)}"],
             ["MARGIN", "supply / demand - 1", f"{marg:+.1f} %" if marg is not None else "?"]]
    pcol = [None] * (len(prow) - 1) + ["#c62828" if (marg is not None and marg < 0) else "#2e7d32"]
    lrow, lcol = [], []
    for ln in links:
        u = ln.get("utilisation")
        lrow.append([ln["id"], f"{ln.get('from', '?')} → {ln.get('to', '?')}", ln.get("mode", ""), link_items(ln),
                     link_units(ln), link_cap(ln), f"{u * 100:.0f} %" if u is not None else "", f"{fmt(ln.get('lengthM', 0))}"])
        lcol.append(LOAD_COL.get(link_load(ln)[0]))
    slot_modes = any(ln.get("capacity") is None and ln.get("capacitySlotsPerMin") is not None for ln in links)
    srow = []
    for s in sites:
        kind = s.get("kind", "")
        if kind == "outpost":
            byp = defaultdict(list)
            for n in s.get("nodes") or []:
                byp[(PURITY.get(n.get("purity"), "?"), n.get("miner") or "")].append(short_node(n.get("id", "?")))
            what = site_flow(s) + " · " + ", ".join(f"{join_ids(v)} ({p_}{' ' + m_ if m_ else ''})" for (p_, m_), v in sorted(byp.items()))
        elif kind == "power":
            wt = s.get("water") or {}
            what = f"{fmt(s.get('producedMW', 0))} MW" + (f", water × {wt.get('extractors')}" + (f" {fmt(wt['perMin'])} m³/min" if wt.get("perMin") else "")
                                                         + (" (unconfirmed)" if wt.get("confirmed") is False else "") if wt else "")
        elif kind == "production":
            what = f"{s.get('item', '')} {fmt(s.get('rate', 0))}/min · {fmt(s.get('powerMW', 0))} MW"
        else:
            what = hub_sub(s) if s.get("items") else ""
        if s["id"] in fps:
            what = f"{fmt(fps[s['id']]['size'][0])}×{fmt(fps[s['id']]['size'][1])} m · " + what
        srow.append([s["id"], kind, f"{s['x']:,.0f}", f"{s['y']:,.0f}", f"{s.get('z', 0):,.0f}", what])
    gate_lines = []
    spg, clear_m = siteplan_gates(src)
    for g, v in list((mp.get("gates") or {}).items()) + [(g_, v_) for g_, v_ in spg.items() if g_ not in (mp.get("gates") or {})]:
        ok = v.get("pass") if isinstance(v, dict) else bool(v)
        fl = v.get("failed", []) if isinstance(v, dict) else []
        gate_lines.append((f"{g}: {'PASS' if ok else 'FAIL'}" + (f" — {'; '.join(map(str, fl))}" if fl else ""), "#2e7d32" if ok else "#c62828"))
        gate_lines += [(f"NOTE ({g}): {w}", "#b26a00") for w in ((v.get("warnings") or []) if isinstance(v, dict) and g in spg else [])]
    gate_lines += [("ISSUE: " + str(i), "#c62828") for i in mp.get("issues") or []]
    for a_, b_, ib in overl:
        why = f"slab rectangles from {fps[a_]['model'] if fps[a_]['anchor'] == 'siteplan.json' else 'the facility models'}"
        gate_lines.append((f"FOOTPRINT OVERLAP: {a_} × {b_}, {fmt(ib[2] - ib[0])} × {fmt(ib[3] - ib[1])} m ({why}; red hatch)", "#c62828"))
        if sheet[0] == 1:
            warnings.append(f"{base}: footprints of {a_} and {b_} overlap by {fmt(ib[2] - ib[0])} × {fmt(ib[3] - ib[1])} m")
    gate_lines += [("NOTE: " + str(i), "#b26a00") for i in mp.get("warnings") or []]
    meta = mp.get("meta") or {}
    sol = meta.get("solver") or {}
    kv = [("BASE", meta.get("name", "")), ("TIER", str(meta.get("tier", "?")) + (f" · designer {meta['designer']}" if meta.get("designer") else "")
                                                   + (f" · belts to {meta['belt']}" if meta.get("belt") else "") + (f" · miners {meta['miner']}" if meta.get("miner") else "")),
          ("SOLVER", " · ".join(str(v) for v in (sol.get("name") or sol.get("engine"), sol.get("status")) if v) or "-"),
          ("SITES", f"{len(sites)} ({', '.join(f'{n} {k_}' for k_, n in sorted(Counter(s.get('kind', '') for s in sites).items()))})"),
          ("LINKS", f"{len(links)} ({', '.join(f'{n} {k_}' for k_, n in sorted(Counter(ln.get('mode', '') for ln in links).items()))})")]
    if shorten:
        kv.append(("NODES", "short tags: RN-80 = save actor BP_ResourceNode80"))
    if fps:
        nsp = sum(1 for f_ in fps.values() if f_["anchor"] == "siteplan.json")
        kv.append(("FOOTPRINTS", f"{len(fps)} of {len(sites)} slabs from " + ("siteplan.json" if nsp == len(fps) else
                                 f"siteplan.json ({nsp}) and the facility models' origin ({len(fps) - nsp})" if nsp else "the facility models' origin")
                   + (f"; G0 site plan: {fmt(clear_m)} m road clearance between slabs" if clear_m else "")))
    bio = Counter(s.get("biome") for s in sites if s.get("biome"))
    if bio:
        kv.append(("BIOMES", ", ".join(f"{b_} ({n_})" for b_, n_ in sorted(bio.items(), key=lambda kv_: (-kv_[1], kv_[0])))))
    if sheet[1] > 1:
        kv.append(("SHEETS", "1 overview (DETAIL A boxed), 2 DETAIL A: hub area at a larger scale"))
    key_h = 12 + len(kv) * 5.0
    PW = PANEL_W
    wa = PW - 6
    legend_n = 7 + len({s.get("kind") for s in sites}) + len({ln.get("mode") for ln in links}) + (1 if (detail or view) else 0) + (1 if pw.get("source") == "grid" else 0)

    def panel_need(u):
        hh = key_h + 9 + math.ceil(legend_n / 2) * 5.0 * u + 2
        for rows in (prow, lrow, srow):
            hh += 1.5 + 5.2 + (len(rows) + 1) * 4.0 * u + 2.5
        hh += (4.0 * u if slot_modes else 0) + 7
        hh += sum(len(wrap(t, wa - 6, 2.0 * u, "GA-NARROW")) * 3.3 * u + 0.6 for t, _ in gate_lines)
        return hh + 68 + 3

    pick = None
    for sname, swd, sht in [s_ for s_ in SHEETS if size in (None, s_[0])]:
        aw, ah = swd - 20 - 10 - PW - 4 - 16, sht - 20 - 16 - (14 if view else 0)     # a detail keeps clear of the title band
        kmin = max((ex1 - ex0) * (1.0 if view else 1.12) / aw, (ey1 - ey0) * (1.0 if view else 1.12) / ah, 1e-9)
        scale = next((s_ for s_ in SITE_SCALES if s_ / 1000 >= kmin), SITE_SCALES[-1])
        u = next((u for u in (1.5, 1.4, 1.3, 1.2, 1.1, 1.05, 1.0, 0.95, 0.9, 0.85, 0.8) if panel_need(u) <= sht - 20), None)
        if view:                    # detail sheet: the largest scale any sheet gives, smallest sheet on a tie
            if pick is None or (u and scale < pick[3]):
                pick = (sname, swd, sht, scale, u or 0.75)
            continue
        pick = (sname, swd, sht, scale, u or 0.75)
        if u and scale <= 5000:
            break
    sname, swd, sht, scale, u = pick
    k = scale / 1000
    M = lambda mm: mm * k  # noqa: E731
    doc = new_doc(k)
    cv = Canvas(doc, k)
    px0, px1, py0, py1 = 24, swd - 10 - PW - 4, 14, sht - 14 - (16 if view else 0)
    cx, cy = (ex0 + ex1) / 2, (ey0 + ey1) / 2
    ox = cx - (px0 + px1) / 2 * k
    oy = cy - (py0 + py1) / 2 * k
    sh = Sheet(cv, sname, swd, sht, k, ox, oy)
    Lb, Bb, Rb, Tb = frame(sh)
    cv.reserve((*sh.P(Rb - PW, Bb), *sh.P(Rb, Tb)))
    vx0, vy0 = sh.P(Lb, Bb)
    vx1, vy1 = sh.P(Rb - PW, Tb)
    for b_ in ((*sh.P(0, 0), *sh.P(Lb, sht)), (*sh.P(0, 0), *sh.P(swd, Bb)), (*sh.P(0, Tb), *sh.P(swd, sht))):   # keep labels inside the frame
        cv.reserve(b_)
    fb = (vx0 + M(2.5), vy0 + M(2.5), vx1 - M(2.5), vy1 - M(20 if view else 2.5))    # detail: links are cut below the title band
    inview = lambda x, y: fb[0] <= x <= fb[2] and fb[1] <= y <= fb[3]  # noqa: E731
    compact = lambda x, y: bool(detail) and detail[0] <= x <= detail[2] and detail[1] <= y <= detail[3]  # noqa: E731
    # ---- world grid
    step = next((g for g in (50, 100, 200, 250, 500, 1000, 2000, 5000) if g / k >= 25), 5000)
    grid_labels = []
    gx = math.ceil(vx0 / step) * step
    while gx < vx1:
        cv.line((gx, vy0), (gx, vy1), "C-SITE-GRID", lw=13)
        grid_labels.append((f"X {gx:,.0f}", [(gx + M(0.8), vy0 + M(1.5), "BL", 0), (gx + M(0.8), vy1 - M(1.5), "TL", 0)]))
        gx += step
    gy = math.ceil(vy0 / step) * step
    while gy < vy1:
        cv.line((vx0, gy), (vx1, gy), "C-SITE-GRID", lw=13)
        grid_labels.append((f"Y {-gy:,.0f}", [(vx0 + M(1.5), gy + M(0.8), "BL", 0), (vx1 - M(1.5), gy + M(0.8), "BR", 0)]))
        gy += step
    # ---- title (top-left of the drawing field), north arrow (top-right), scale bar (bottom-left)
    ttl = (f"DETAIL A — HUB AREA — {meta.get('name', '')}" if view else f"REGIONAL SITE PLAN — {meta.get('name', '')}").upper().strip(" —")
    sh.text(ttl, Lb + 6, Tb - 8, 5.0, "A-ANNO-TEXT", "ML", "GA-BOLD")
    sub_t = (f"World metres (game cm / 100). Plan north up; the game's world Y runs south, so Y labels are world values and grow downwards. "
             f"Tier {meta.get('tier', '?')}; grid {step} m.") + (" Links leaving the window are cut at the frame (TO / FROM notes); see sheet 1." if view else "")
    sh.text(sub_t, Lb + 6, Tb - 14, 2.4, "A-ANNO-TEXT", "ML", "GA-NARROW", color="#444444")
    cv.reserve((*sh.P(Lb, Tb - 18), *sh.P(Lb + 6 + tw(ttl, 5.0, "GA-BOLD") + 10, Tb)))
    cv.reserve((*sh.P(Lb + 4, Tb - 17), *sh.P(Lb + 8 + tw(sub_t, 2.4, "GA-NARROW") + 4, Tb - 11)))
    nx, ny, nr = Rb - PW - 22, Tb - 24, 11
    cv.circle(sh.P(nx, ny), nr * k, "A-ANNO-SYMB", lw=25)
    cv.solid([sh.P(nx, ny + nr - 1), sh.P(nx - 4.5, ny - nr + 3), sh.P(nx, ny - nr + 6.5)], "A-ANNO-SYMB", 7)
    sh.pline([(nx, ny + nr - 1), (nx + 4.5, ny - nr + 3), (nx, ny - nr + 6.5)], "A-ANNO-SYMB", closed=True, lw=25)
    sh.text("N", nx, ny + nr + 3.2, 4.0, "A-ANNO-SYMB", "MC", "GA-BOLD")
    sh.text("PLAN NORTH", nx, ny - nr - 3.0, 1.9, "A-ANNO-SYMB", "MC", "GA-NARROW")
    cv.reserve((*sh.P(nx - nr - 2, ny - nr - 6), *sh.P(nx + nr + 2, ny + nr + 6)))
    bar = next((b for b in (50, 100, 200, 250, 500, 1000, 2000, 2500, 5000, 10000) if b / k >= 60), 10000)
    bx0, by0 = Lb + 8, Bb + 10
    nseg = 5 if bar % 5 == 0 else 4
    for i in range(nseg):
        a_, b_ = bx0 + i * bar / k / nseg, bx0 + (i + 1) * bar / k / nseg
        if i % 2 == 0:
            sh.fill(a_, by0, b_, by0 + 2.2, "A-ANNO-SYMB", "#222222")
        sh.rect(a_, by0, b_, by0 + 2.2, "A-ANNO-SYMB", lw=18)
        sh.text(fmt(i * bar / nseg), a_, by0 + 4.0, 2.0, "A-ANNO-SYMB", "BC", "GA-NARROW")
    sh.text(f"{fmt(bar)} m", bx0 + bar / k, by0 + 4.0, 2.0, "A-ANNO-SYMB", "BC", "GA-NARROW")
    sh.text(f"SCALE 1:{scale}", bx0, by0 - 3.2, 2.2, "A-ANNO-SYMB", "ML", "GA-NBOLD")
    cv.reserve((*sh.P(bx0 - 2, by0 - 6), *sh.P(bx0 + bar / k + 8, by0 + 8)))
    for t, cands in grid_labels:
        cv.place(t, cands, M(1.8), "C-SITE-GRID", "GA-NARROW", "#8a8a8a", force=False)
    # ---- links (under the sites), cut at the frame
    pair = defaultdict(list)
    for ln in links:
        pair[tuple(sorted((ln.get("from", ""), ln.get("to", ""))))].append(ln["id"])
    geo, cuts = {}, []

    def anchor_v(s_):
        """Link end: the footprint centre, or on a detail sheet the centre of the visible part of a footprint the frame cuts."""
        c_ = anchor(s_)
        if not view or s_["id"] not in fps or inview(*c_):
            return c_
        bb = fps[s_["id"]]["box"]
        vb = (max(bb[0], fb[0] + M(4)), max(bb[1], fb[1] + M(4)), min(bb[2], fb[2] - M(4)), min(bb[3], fb[3] - M(4)))
        return ((vb[0] + vb[2]) / 2, (vb[1] + vb[3]) / 2) if vb[0] < vb[2] and vb[1] < vb[3] else c_
    for ln in links:
        a, b = sid.get(ln.get("from")), sid.get(ln.get("to"))
        mode = ln.get("mode", "belt")
        if ln.get("points") and mode != "drone":
            path = [W2D(p[0], p[1]) for p in ln["points"]]
        elif a and b:
            path = [anchor_v(a), anchor_v(b)]
        else:
            if sheet[0] == 1:
                warnings.append(f"link {ln['id']}: unknown site {ln.get('from')} or {ln.get('to')}")
            continue
        path = dedup_xy(path)
        if len(path) < 2:
            continue
        grp = pair[tuple(sorted((ln.get("from", ""), ln.get("to", ""))))]
        off = (grp.index(ln["id"]) - (len(grp) - 1) / 2) * M(3.2)
        if off and not ln.get("points"):
            (x0_, y0_), (x1_, y1_) = path[0], path[-1]
            L_ = math.hypot(x1_ - x0_, y1_ - y0_)
            sgn = 1 if (ln.get("from", "") <= ln.get("to", "")) else -1
            nx_, ny_ = -(y1_ - y0_) / L_ * sgn, (x1_ - x0_) / L_ * sgn
            path = [(x + nx_ * off, y + ny_ * off) for x, y in path]
        pieces, cur = [], []
        for p, q in zip(path, path[1:]):
            c_ = clip_seg(p, q, fb)
            if not c_:
                if cur:
                    pieces.append(cur)
                    cur = []
                continue
            a_, b_, ca_, cb_ = c_
            if ca_ or not cur:
                if cur:
                    pieces.append(cur)
                cur = [a_]
                if ca_:
                    cuts.append((a_, (q[0] - p[0], q[1] - p[1]), f"FROM {ln.get('from', '?')} ({ln['id']})", ln["id"]))
            cur.append(b_)
            if cb_:
                pieces.append(cur)
                cur = []
                cuts.append((b_, (p[0] - q[0], p[1] - q[1]), f"TO {ln.get('to', '?')} ({ln['id']})", ln["id"]))
        if cur:
            pieces.append(cur)
        pieces = [pc for pc in pieces if len(pc) >= 2 and sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in zip(pc, pc[1:])) > M(1)]
        if not pieces:
            continue
        col, lt, lw = LINK_STYLE.get(mode, ("#455a64", "Continuous", 35))
        u_ = ln.get("utilisation")
        for pc in pieces:
            if mode == "pipe":
                cv.pline(pc, "C-SITE-LINK", color=tint(col, 0.6), lw=13, const_width=M(1.4))
                cv.pline(pc, "C-SITE-LINK", color=col, lw=lw)
            elif mode == "train":
                cv.pline(pc, "C-SITE-LINK", color=col, lw=lw)
                for p, q in zip(pc, pc[1:]):
                    L_ = math.hypot(q[0] - p[0], q[1] - p[1])
                    ux, uy = (q[0] - p[0]) / L_, (q[1] - p[1]) / L_
                    n_ = int(L_ / M(4))
                    for i in range(1, n_):
                        x_, y_ = p[0] + ux * i * M(4), p[1] + uy * i * M(4)
                        cv.line((x_ - uy * M(1.2), y_ + ux * M(1.2)), (x_ + uy * M(1.2), y_ - ux * M(1.2)), "C-SITE-LINK", color=col, lw=25)
            else:
                cv.pline(pc, "C-SITE-LINK", color=col, lw=lw, lt=lt)
            for p, q in zip(pc, pc[1:]):
                cv.reserve((min(p[0], q[0]) - M(1), min(p[1], q[1]) - M(1), max(p[0], q[0]) + M(1), max(p[1], q[1]) + M(1)), hard=False, owner=ln["id"])
        seg = max(((p, q) for pc in pieces for p, q in zip(pc, pc[1:])), key=lambda pq: math.hypot(pq[1][0] - pq[0][0], pq[1][1] - pq[0][1]))
        geo[ln["id"]] = (seg, col, u_)
        (xa, ya), (xb, yb) = seg
        Ls = math.hypot(xb - xa, yb - ya)
        if Ls > M(20):
            d = ((xb - xa) / Ls, (yb - ya) / Ls)
            for t in (0.3, 0.7):
                cv.arrow((xa + d[0] * Ls * t, ya + d[1] * Ls * t), d, M(3.0), "C-SITE-LINK", col)
    sfeat = summary.setdefault("features", {})
    sfeat["powerLines"] = sorted(set(sfeat.get("powerLines", [])) | {ln["id"] for ln in links if ln.get("mode") == "power" and ln["id"] in geo})
    sfeat["hub"] = any(s_.get("kind") == "storage" for s_ in sites)
    # ---- grid tie-in: where the plan takes its power from the existing grid (the line end it starts at)
    if pw.get("source") == "grid" and pw.get("tieIn"):
        tx_, ty_ = W2D(pw["tieIn"][0], pw["tieIn"][1])
        if inview(tx_, ty_):
            sfeat["gridTieIn"] = [round(float(v), 1) for v in pw["tieIn"][:2]]
            r_ = M(2.6)
            sq = [(tx_, ty_ + r_), (tx_ + r_, ty_), (tx_, ty_ - r_), (tx_ - r_, ty_)]
            cv.hatch([sq], "C-SITE-LINK", "#fff3c4")
            cv.pline(sq + [sq[0]], "C-SITE-LINK", color=LINK_STYLE["power"][0], lw=50)
            cv.text("G", tx_, ty_, M(2.2), "C-SITE-LINK", "MC", "GA-BOLD", color="#8a6400", reserve=False)
            cv.reserve((tx_ - r_, ty_ - r_, tx_ + r_, ty_ + r_), owner="GRID")
            cv.text("GRID TIE-IN", tx_ + r_ + M(1.2), ty_ - M(1.2), M(2.4), "C-SITE-LINK", "TL", "GA-NBOLD", color="#8a6400")
            cv.text(f"existing line end · {fmt(pw.get('spareMW', 0))} MW spare (input)", tx_ + r_ + M(1.2), ty_ - M(4.6), M(1.9), "C-SITE-LINK", "TL",
                    "GA-NARROW", color="#8a6400")
    # ---- sites
    sbox = {}
    for s in sites:
        x, y = W2D(s["x"], s["y"])
        fb_s = fps.get(s["id"], {}).get("box")
        if not inview(x, y) and not (fb_s and fb_s[0] < fb[2] and fb[0] < fb_s[2] and fb_s[1] < fb[3] and fb[1] < fb_s[3]):
            continue
        kind = s.get("kind", "")
        col = SITE_COL.get(kind, "#607d8b")
        fpb = fps.get(s["id"], {}).get("box")
        if kind == "outpost" and s.get("nodes"):
            nps = [W2D(n["x"], n["y"]) for n in s["nodes"]] + [(x, y)] + ([fpb[:2], fpb[2:]] if fpb else [])
            b = (min(p[0] for p in nps) - M(4), min(p[1] for p in nps) - M(4), max(p[0] for p in nps) + M(4), max(p[1] for p in nps) + M(4))
            cl_ = lambda bb: (max(bb[0], fb[0]), max(bb[1], fb[1]), min(bb[2], fb[2]), min(bb[3], fb[3]))  # noqa: E731
            b, fpb = cl_(b), (cl_(fpb) if fpb else None)
            cv.fillrect(*b, "C-SITE-BLDG", tint(item_col(site_item(s)), 0.85))
            cv.rect(*b, "C-SITE-BLDG", color=shade_hex(item_col(site_item(s)), 0.8), lt="DASHED", lw=35)
            if fpb:
                cv.rect(*fpb, "C-SITE-BLDG", color=shade_hex(item_col(site_item(s)), 0.6), lw=25)
            cv.reserve(b, hard=False, owner=s["id"])
        else:
            if fpb:                 # slab from the facility model, cut at the frame on a detail sheet
                fpb = (max(fpb[0], fb[0]), max(fpb[1], fb[1]), min(fpb[2], fb[2]), min(fpb[3], fb[3]))
                x, y = (fpb[0] + fpb[2]) / 2, (fpb[1] + fpb[3]) / 2
                hw, hl = max((fpb[2] - fpb[0]) / 2, M(3.5)), max((fpb[3] - fpb[1]) / 2, M(3.5))
            else:
                hw = max(s.get("w", 0) / 2, M(3.5))
                hl = max(s.get("l", 0) / 2, M(3.5))
            b = (x - hw, y - hl, x + hw, y + hl)
            cv.fillrect(*b, "C-SITE-BLDG", tint(col, 0.55))
            cv.rect(*b, "C-SITE-BLDG", color=shade_hex(col, 0.75), lw=50)
            cv.reserve(b)
            if kind == "power":
                cv.text("PWR", x, y, min(M(2.0), (b[2] - b[0]) * 0.6 / tw("PWR", 1, "GA-BOLD")), "C-SITE-BLDG", "MC", "GA-BOLD", color="#ffffff", reserve=False)
        sbox[s["id"]] = b
        wsite = (s.get("water") or {}).get("site")
        if wsite and inview(*W2D(*wsite[:2])):
            wx, wy = W2D(*wsite[:2])
            cv.circle((wx, wy), M(2.0), "C-SITE-NODE", color=ITEM_COL["Water"], lw=35)
            cv.text("W", wx, wy, M(2.2), "C-SITE-NODE", "MC", "GA-BOLD", color=ITEM_COL["Water"])
            cv.place(f"WATER × {s['water'].get('extractors', '?')} ({s['id']})", [(wx + M(2.8), wy, "ML", 0), (wx - M(2.8), wy, "MR", 0), (wx, wy - M(2.8), "TC", 0)],
                     M(1.9), "C-SITE-NODE", "GA-NARROW", ITEM_COL["Water"], force=False)
    for a_, b_, ib in overl:          # footprint clashes: red hatch
        hatch45(cv, *ib, M(1.2), "C-SITE-BLDG", "#c62828")
        cv.rect(*ib, "C-SITE-BLDG", color="#c62828", lw=35)
    # ---- resource nodes: coloured by item, purity letter, in-use nodes ringed
    nodes_v = [nd for nd in list(used.values()) + others if inview(*W2D(nd["x"], nd["y"]))]
    for nd in nodes_v:
        x, y = W2D(nd["x"], nd["y"])
        on = nd.get("id") in used or nd.get("used")
        col = item_col(nd.get("item"))
        r = M(2.1) if on else M(1.6)
        cv.hatch([[(x + r * math.cos(t / 16 * math.tau), y + r * math.sin(t / 16 * math.tau)) for t in range(16)]], "C-SITE-NODE", col if on else tint(col, 0.45))
        cv.circle((x, y), r, "C-SITE-NODE", color="#111111" if on else shade_hex(col, 0.8), lw=50 if on else 18)
        if on:
            cv.circle((x, y), r + M(0.8), "C-SITE-NODE", color="#111111", lw=25)
        cv.text(PURITY.get(nd.get("purity"), "?"), x, y, r * 0.95, "C-SITE-NODE", "MC", "GA-BOLD", color="#ffffff", reserve=False)
        cv.reserve((x - r - M(1), y - r - M(1), x + r + M(1), y + r + M(1)))
    # ---- DETAIL A window on the overview
    if detail:
        cv.rect(*detail, "A-ANNO-SYMB", color="#37474f", lt="PHANTOM", lw=35)
        lab = "DETAIL A — HUB AREA, SEE SHEET 2"
        cv.place(lab, [(detail[0], detail[3] + M(1.2), "BL", 0), (detail[2], detail[3] + M(1.2), "BR", 0), (detail[0], detail[1] - M(1.2), "TL", 0),
                       (detail[2], detail[1] - M(1.2), "TR", 0), (detail[0] + M(1.2), detail[3] - M(1.2), "TL", 0)], M(2.4), "A-ANNO-SYMB", "GA-BOLD", "#37474f")
    # ---- labels: sites, links (cut notes), used nodes, other nodes
    for s in sites:
        if s["id"] not in sbox:
            continue
        b = sbox[s["id"]]
        kind = s.get("kind", "")
        col = shade_hex(SITE_COL.get(kind, "#607d8b"), 0.7)
        if kind == "outpost":
            sub = f"OUTPOST · {site_flow(s)}"
        elif kind == "power":
            g = (s.get("generator") or "").replace("Build_Generator", "").replace("_C", "")
            sub = f"POWER · {s.get('count', '?')} × {g} · {fmt(s.get('producedMW', 0))} MW"
        elif kind == "production":
            sub = f"FACTORY · {s.get('item', '')} {fmt(s.get('rate', 0))}/min · {fmt(s.get('powerMW', 0))} MW"
        elif kind == "storage":
            sub = f"STORAGE HUB · {hub_sub(s)}"
        else:
            sub = kind.upper()
        lines = [(s["id"], M(3.2), "GA-BOLD", col)] + ([] if compact(*W2D(s["x"], s["y"])) else [(sub, M(2.0), "GA-NARROW", "#333333")])
        g_ = M(1.5)
        cands = [(b[2] + g_, b[3], "L"), (b[0] - g_, b[3], "R"), ((b[0] + b[2]) / 2, b[1] - g_, "C"), ((b[0] + b[2]) / 2, b[3] + M(8.5), "C"),
                 (b[2] + g_, b[1] + M(4), "L"), (b[0] - g_, b[1] + M(4), "R"), (b[2] + g_, b[3] + M(6), "L"), (b[0] - g_, b[3] + M(6), "R"),
                 (b[2] + g_, b[1] - M(2), "L"), (b[0] - g_, b[1] - M(2), "R")]
        if not place_stack(cv, lines, cands, "C-SITE-BLDG", ignore=(s["id"],)):
            warnings.append(f"{base}: no free room for the label of site {s['id']} (drawn over other text)")
    for pt, d, txt, lid in cuts:          # where a link leaves the window: the site it comes from / goes to
        L_ = math.hypot(*d) or 1.0
        ux, uy = d[0] / L_, d[1] / L_
        ang = math.degrees(math.atan2(uy, ux))
        al = "ML"
        if ang > 90 + 1e-6 or ang <= -90 + 1e-6:
            ang = ang - 180 if ang > 0 else ang + 180
            al = "MR"
        nxp, nyp = -math.sin(math.radians(ang)), math.cos(math.radians(ang))
        if txt.startswith("FROM"):           # arrow into the window where the link comes in, out of it where it leaves
            cv.arrow((pt[0] + ux * M(3.0), pt[1] + uy * M(3.0)), (ux, uy), M(2.6), "C-SITE-LINK", "#37474f")
        else:
            cv.arrow((pt[0] - ux * M(0.2), pt[1] - uy * M(0.2)), (-ux, -uy), M(2.6), "C-SITE-LINK", "#37474f")
        base_ = (pt[0] + ux * M(3.5), pt[1] + uy * M(3.5))
        cands = [(base_[0] + nxp * M(1.6), base_[1] + nyp * M(1.6), al, ang), (base_[0] - nxp * M(1.6), base_[1] - nyp * M(1.6), al, ang)]
        if not cv.place(txt, cands, M(2.0), "C-SITE-LINK", "GA-NBOLD", "#37474f", force=False, ignore=(lid,)):
            cv.place(txt.split(" (")[0], cands, M(1.8), "C-SITE-LINK", "GA-NBOLD", "#37474f", ignore=(lid,))
    for ln in links:
        if ln["id"] not in geo:
            continue
        ((xa, ya), (xb, yb)), col, u_ = geo[ln["id"]]
        ang = math.degrees(math.atan2(yb - ya, xb - xa))
        if ang > 90 + 1e-6:
            ang -= 180
        elif ang <= -90 + 1e-6:
            ang += 180
        up = (-math.sin(math.radians(ang)), math.cos(math.radians(ang)))
        lv_, ltxt = link_load(ln)
        over = lv_ is not None
        lcol_ = LOAD_COL.get(lv_)
        short = compact((xa + xb) / 2, (ya + yb) / 2)
        trip = (ln.get("trip") or {}).get("roundTripMin")
        if short:
            l1 = f"{ln['id']}" + (f" {ltxt}" if over else "")
            l2 = None
        else:
            l1 = f"{ln['id']} {ln.get('mode', '').upper()} · {link_items(ln)}"
            l2 = (f"{link_units(ln)} · {fmt(ln.get('lengthM', 0))} m" + (f" · {trip:.1f} min trip" if trip else "")
                  + (f" · {u_ * 100:.0f} %" if u_ is not None else "") + (f" {ltxt}" if over else ""))
        h1, h2 = (M(2.0), M(1.9)) if short else (M(2.2), M(1.9))
        placed = False
        variants = ((1.0, "BC", -1.0, "TC"), (1.0 + 1.45 * 1.9 + 0.4, "BC", 1.0, "BC"), (-1.0, "TC", -1.0 - 1.45 * 2.2 - 0.4, "TC")) if l2 else \
            ((1.0, "BC", 0, ""), (-1.0, "TC", 0, ""))
        for soft in (True, False):
            for t in (0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8, 0.12, 0.88):
                px, py = xa + (xb - xa) * t, ya + (yb - ya) * t
                for o1, a1, o2, a2 in variants:
                    p1 = (px + up[0] * M(o1), py + up[1] * M(o1), a1)
                    p2 = (px + up[0] * M(o2), py + up[1] * M(o2), a2)
                    b1 = tbox(l1, p1[0], p1[1], h1, a1, "GA-NBOLD", ang)
                    if cv.hit(grow(b1, M(0.4)), soft, (ln["id"],)):
                        continue
                    if l2 and cv.hit(grow(tbox(l2, p2[0], p2[1], h2, a2, "GA-NARROW", ang), M(0.4)), soft, (ln["id"],)):
                        continue
                    placed = (p1, p2)
                    break
                if placed:
                    break
            if placed:
                break
        lab_col = lcol_ if over else shade_hex(col, 0.85)
        if not placed:              # no room along the line: horizontal label off the line, with a leader to a point on it
            stack = [(l1, h1, "GA-NBOLD", lab_col)] + ([(l2, h2, "GA-NARROW", lcol_ if over else "#333333")] if l2 else [])
            done = False
            for ta in (0.5, 0.35, 0.65, 0.2, 0.8):
                px, py = xa + (xb - xa) * ta, ya + (yb - ya) * ta
                cands = []
                for rr in (10, 16, 24, 34):
                    for a_ in range(0, 360, 30):
                        dx, dy = math.cos(math.radians(a_ + 15)), math.sin(math.radians(a_ + 15))
                        al = "L" if dx > 0.3 else "R" if dx < -0.3 else "C"
                        c_ = (px + dx * M(rr), py + dy * M(rr) + (M(5.4) if abs(dx) <= 0.3 and dy > 0 else M(2.6)), al)
                        n_ = max(2, int(rr / 1.5))       # the leader must not cross text or sites
                        if not any(cv.hit((px + (c_[0] - px) * i / n_ - M(0.3), py + (c_[1] - py) * i / n_ - M(0.3),
                                           px + (c_[0] - px) * i / n_ + M(0.3), py + (c_[1] - py) * i / n_ + M(0.3)), False, (ln["id"],))
                                   for i in range(1, n_) if rr * i / n_ > 3.0):
                            cands.append(c_)
                before = len(cv.msp)
                if cands and place_stack(cv, stack, cands, "C-SITE-LINK", ignore=(ln["id"],), force=False):
                    t0 = list(cv.msp)[before]
                    hal = t0.dxf.halign
                    ap_ = t0.dxf.align_point if hal else t0.dxf.insert
                    ax_, ay_ = ap_.x, ap_.y
                    bx_ = tbox(l1, ax_, ay_, h1, "T" + {0: "L", 1: "C", 2: "R"}[hal], "GA-NBOLD")
                    ex_ = min(max(px, bx_[0]), bx_[2])
                    ey_ = bx_[3] if py > bx_[3] else bx_[1] - (1.45 * h2 if l2 else 0) if py < bx_[1] else py
                    cv.line((px, py), (ex_, ey_), "C-SITE-LINK", color=lab_col, lw=13)
                    cv.circle((px, py), M(0.5), "C-SITE-LINK", color=lab_col, lw=35)
                    done = True
                    break
            if done:
                continue
            px, py = (xa + xb) / 2, (ya + yb) / 2
            cv.overlaps += 1
            warnings.append(f"{base}: no free room for the label of {ln['id']} (drawn over other text)")
            placed = ((px + up[0] * M(1.0), py + up[1] * M(1.0), "BC"), (px - up[0] * M(1.0), py - up[1] * M(1.0), "TC"))
        cv.text(l1, placed[0][0], placed[0][1], h1, "C-SITE-LINK", placed[0][2], "GA-NBOLD", rot=ang, color=lab_col)
        if l2:
            cv.text(l2, placed[1][0], placed[1][1], h2, "C-SITE-LINK", placed[1][2], "GA-NARROW", rot=ang, color=lcol_ if over else "#333333")
    for nd in nodes_v:
        x, y = W2D(nd["x"], nd["y"])
        on = nd.get("id") in used or nd.get("used")
        pur = nd.get("purity", "?")
        if on:
            lines = [(short_node(nd.get("id", "")), M(1.8), "GA-NBOLD", "#111111")]
        else:
            lines = [(f"{short_node(nd.get('id', ''))} {nd.get('item', '')} ({pur})", M(1.7), "GA-NARROW", "#777777")]
        r = M(3.2)
        cands = [(x + r, y + M(1.2), "L"), (x - r, y + M(1.2), "R"), (x, y - r, "C"), (x, y + r + M(5), "C"), (x + r, y + M(4), "L"),
                 (x - r, y + M(4), "R"), (x + r, y - M(1.5), "L"), (x - r, y - M(1.5), "R")]
        place_stack(cv, lines, cands, "C-SITE-NODE", force=False)
    # ---- side panel: key, legend, power balance, link schedule, site schedule, gates and issues, title block
    x0, y0, x1, y1 = Rb - PW, Bb, Rb, Tb
    pad = 3.0
    xa = x0 + pad
    sh.line(x0, y0, x0, y1, "A-ANNO-TTLB", lw=50)
    y = y1
    sh.text("KEY — BASE", xa, y - 4, 2.8, "A-ANNO-SYMB", "ML", "GA-BOLD")
    for i, (kk, v) in enumerate(kv):
        sh.text(kk, xa, y - 10.5 - i * 5.0, 2.2, "A-ANNO-SYMB", "ML", "GA-NBOLD")
        sh.text(v, xa + 17, y - 10.5 - i * 5.0, 2.2, "A-ANNO-SYMB", "ML", "GA-NARROW", wmax=wa - 17)
    y -= key_h
    sh.line(x0, y, x1, y, "A-ANNO-TTLB", lw=25)
    # legend
    y -= 1.5
    sh.text("LEGEND", xa, y - 2.6, 2.8, "A-ANNO-LEGN", "ML", "GA-BOLD")
    y -= 5.5

    def node_sym(on, pur):
        def fn(sh_, x, y_, w, k_):
            c_ = sh_.P(x + w / 2, y_)
            r = (2.1 if on else 1.6) * k_
            sh_.cv.hatch([[(c_[0] + r * math.cos(t / 16 * math.tau), c_[1] + r * math.sin(t / 16 * math.tau)) for t in range(16)]], "C-SITE-NODE",
                         ITEM_COL["Iron Ore"] if on else tint(ITEM_COL["Iron Ore"], 0.45))
            sh_.cv.circle(c_, r, "C-SITE-NODE", color="#111111" if on else "#8a8a8a", lw=50 if on else 18)
            if on:
                sh_.cv.circle(c_, r + 0.8 * k_, "C-SITE-NODE", color="#111111", lw=25)
            sh_.cv.text(pur, *c_, r * 0.95, "C-SITE-NODE", "MC", "GA-BOLD", color="#ffffff", reserve=False)
        return fn

    def site_sym(kind):
        def fn(sh_, x, y_, w, k_):
            col = SITE_COL.get(kind, "#607d8b")
            if kind == "outpost":
                sh_.fill(x + 1, y_ - 2, x + w - 1, y_ + 2, "C-SITE-BLDG", tint(ITEM_COL["Iron Ore"], 0.85))
                sh_.rect(x + 1, y_ - 2, x + w - 1, y_ + 2, "C-SITE-BLDG", color=shade_hex(ITEM_COL["Iron Ore"], 0.8), lt="DASHED", lw=35)
            else:
                sh_.fill(x + 3, y_ - 2, x + w - 3, y_ + 2, "C-SITE-BLDG", tint(col, 0.55))
                sh_.rect(x + 3, y_ - 2, x + w - 3, y_ + 2, "C-SITE-BLDG", color=shade_hex(col, 0.75), lw=50)
        return fn

    def link_sym(mode):
        def fn(sh_, x, y_, w, k_):
            col, lt, lw = LINK_STYLE.get(mode, ("#455a64", "Continuous", 35))
            if mode == "pipe":
                sh_.pline([(x, y_), (x + w, y_)], "C-SITE-LINK", color=tint(col, 0.6), lw=13, const_width=1.4 * k_)
                sh_.line(x, y_, x + w, y_, "C-SITE-LINK", color=col, lw=lw)
            elif mode == "train":
                sh_.line(x, y_, x + w, y_, "C-SITE-LINK", color=col, lw=lw)
                for i in range(1, 4):
                    sh_.line(x + i * w / 4, y_ - 1.2, x + i * w / 4, y_ + 1.2, "C-SITE-LINK", color=col, lw=25)
            else:
                sh_.line(x, y_, x + w, y_, "C-SITE-LINK", color=col, lw=lw, lt=lt)
            sh_.cv.arrow(sh_.P(x + w * 0.65, y_), (1, 0), 2.4 * k_, "C-SITE-LINK", col)
        return fn

    def water(sh_, x, y_, w, k_):
        sh_.cv.circle(sh_.P(x + w / 2, y_), 2.0 * k_, "C-SITE-NODE", color=ITEM_COL["Water"], lw=35)
        sh_.text("W", x + w / 2, y_, 2.2, "C-SITE-NODE", "MC", "GA-BOLD", color=ITEM_COL["Water"])

    def grid(sh_, x, y_, w, k_):
        sh_.line(x, y_, x + w, y_, "C-SITE-GRID", lw=13)

    def win(sh_, x, y_, w, k_):
        sh_.rect(x + 1, y_ - 2, x + w - 1, y_ + 2, "A-ANNO-SYMB", color="#37474f", lt="PHANTOM", lw=35)

    def cut(sh_, x, y_, w, k_):
        sh_.line(x, y_, x + w - 3, y_, "C-SITE-LINK", color=LINK_STYLE["belt"][0], lw=50)
        sh_.cv.arrow(sh_.P(x + w, y_), (1, 0), 2.6 * k_, "C-SITE-LINK", "#37474f")

    items = [("Resource node in use (ringed): P pure", node_sym(True, "P")), ("Free node: N normal, I impure", node_sym(False, "N")),
             ("Water extractor group", water), ("World grid line", grid)]
    names = {"storage": "Storage hub", "outpost": "Outpost (dashed, around its nodes)", "power": "Power plant", "production": "Factory",
             "station": "Station"}
    for kind in sorted({s.get("kind", "") for s in sites}):
        items.append((names.get(kind, kind.title()), site_sym(kind)))
    mnames = {"belt": "Belt link (arrows = flow)", "pipe": "Pipe link", "train": "Rail link (train)", "truck": "Road link (truck)", "drone": "Drone route (straight)",
              "power": "Power line (poles; from the tie-in, along the feeders)"}
    for mode in [m_ for m_ in ("belt", "pipe", "train", "truck", "drone", "power") if any(ln.get("mode") == m_ for ln in links)]:
        items.append((mnames[mode], link_sym(mode)))
    if pw.get("source") == "grid" and pw.get("tieIn"):
        def tie(sh_, x, y_, w, k_):
            c_ = sh_.P(x + w / 2, y_)
            r_ = 2.0 * k_
            sq_ = [(c_[0], c_[1] + r_), (c_[0] + r_, c_[1]), (c_[0], c_[1] - r_), (c_[0] - r_, c_[1])]
            sh_.cv.hatch([sq_], "C-SITE-LINK", "#fff3c4")
            sh_.cv.pline(sq_ + [sq_[0]], "C-SITE-LINK", color=LINK_STYLE["power"][0], lw=50)
        items.append(("Grid tie-in: the existing line end (G)", tie))
    lv_all = {link_load(ln)[0] for ln in links}
    items.append(("Red: vehicle link over 90 %, belt / pipe over 100 %", lambda sh_, x, y_, w, k_: sh_.text("L-xx", x + w / 2, y_, 2.2, "C-SITE-LINK", "MC", "GA-NBOLD", color="#c62828")))
    if "full" in lv_all:
        items.append(("Amber: belt / pipe at 90-100 % (allowed)", lambda sh_, x, y_, w, k_: sh_.text("L-xx", x + w / 2, y_, 2.2, "C-SITE-LINK", "MC", "GA-NBOLD", color="#b26a00")))
    if detail:
        items.append(("DETAIL A window (sheet 2); ids only inside", win))
    elif view:
        items.append(("Link cut at the frame: TO / FROM site", cut))
    nrow = math.ceil(len(items) / 2)
    colw = wa / 2
    rh = 5.0 * u
    for i, (label, fn) in enumerate(items):
        cx_ = xa + (i // nrow) * colw
        cy_ = y - (i % nrow) * rh - rh / 2
        fn(sh, cx_ + 1, cy_, 12.0, k)
        sh.text(label, cx_ + 15, cy_, 2.0 * u, "A-ANNO-LEGN", "ML", "GA-NARROW", wmax=colw - 16)
    y -= nrow * rh + 2
    sh.line(x0, y, x1, y, "A-ANNO-TTLB", lw=25)
    y = table(sh, xa, y - 1.5, [("CONSUMER / SOURCE", 40, "L"), ("NOTE", wa - 62, "L"), ("MW", 22, "R")], prow, title="POWER BALANCE",
              h=2.1 * u, rh=4.0 * u, row_colors=pcol, color_cols=(0, 2)) - 2.5
    sh.line(x0, y, x1, y, "A-ANNO-TTLB", lw=25)
    y = table(sh, xa, y - 1.5, [("LINK", 11, "L"), ("FROM → TO", 29, "L"), ("MODE", 10, "L"), ("ITEMS /min", 50, "L"), ("UNITS", 23, "L"),
                                ("CAP.", 14, "R"), ("UTIL.", 11, "R"), ("LEN m", wa - 148, "R")], lrow, title="LINK SCHEDULE", h=2.1 * u, rh=4.0 * u,
              row_colors=lcol, color_cols=(0, 1, 6))
    if slot_modes:
        sh.text("CAP.: items/min for belts (pipes m³/min); 'sl' = freight slots/min for trucks, trains and drones; UTIL. = need / capacity.",
                xa, y - 2.0 * u, 1.8 * u, "A-ANNO-NOTE", "ML", "GA-NARROW", color="#555555", wmax=wa)
        y -= 4.0 * u
    y -= 2.5
    sh.line(x0, y, x1, y, "A-ANNO-TTLB", lw=25)
    y = table(sh, xa, y - 1.5, [("SITE", 18, "L"), ("KIND", 20, "L"), ("X", 16, "R"), ("Y (S+)", 16, "R"), ("Z", 12, "R"), ("KEY DATA", wa - 82, "L")],
              srow, title="SITE SCHEDULE (world metres)", h=2.1 * u, rh=4.0 * u) - 2.5
    sh.line(x0, y, x1, y, "A-ANNO-TTLB", lw=25)
    sh.text("GATES AND ISSUES", xa, y - 4.1, 2.8, "A-ANNO-NOTE", "ML", "GA-BOLD")
    y -= 7.0
    tb_top = y0 + 68
    n = 0
    for t, col in gate_lines:
        lines_ = wrap(t, wa - 6, 2.0 * u, "GA-NARROW")
        if y - 3.3 * u * len(lines_) < tb_top + 1:
            warnings.append(f"{base}: gates / issues truncated (panel full)")
            break
        n += 1
        sh.text(f"{n}.", xa, y - 1.8 * u, 2.0 * u, "A-ANNO-NOTE", "ML", "GA-NBOLD", color=col)
        for ln_ in lines_:
            sh.text(ln_, xa + 5, y - 1.8 * u, 2.0 * u, "A-ANNO-NOTE", "ML", "GA-NARROW", color=col)
            y -= 3.3 * u
        y -= 0.6
    proj = meta.get("name", "")
    code = "".join(w[0] for w in proj.replace("-", " ").split() if w[:1].isalnum()).upper()[:5] or "PRJ"
    tier = f" - TIER {meta['tier']}" if meta.get("tier") is not None else ""
    info = {"project": proj + " — master plan", "title": ("SITE PLAN DETAIL A - HUB AREA" if view else "REGIONAL SITE PLAN") + tier,
            "number": f"{code}-C-{sheet[0]:03d}", "rev": meta.get("rev", "A"), "date": date, "scale": f"1:{scale} @ {sname}",
            "sheet": f"{sheet[0]} of {sheet[1]}", "status": "FOR REVIEW", "units": "m"}
    title_block(sh, x0, y0, PW, info)
    rec = save_dxf(doc, os.path.join(outdir, f"{base}.dxf"), summary, warnings)
    rec.update({"sheet": sname, "scale": f"1:{scale}", "labelOverlaps": cv.overlaps, "sites": len(sbox), "links": len(geo),
                "nodes": {"used": len([n for n in nodes_v if n.get("id") in used]), "free": len([n for n in nodes_v if n.get("id") not in used])}})
    if view:
        rec["window"] = [round(v, 1) for v in (view[0], -view[3], view[2], -view[1])]      # world x0, y0, x1, y1
    render(doc, sh.box(), (swd, sht), os.path.join(outdir, f"{base}.png"), os.path.join(outdir, f"{base}.svg"))
    summary["files"] += [f"{base}.dxf", f"{base}.png", f"{base}.svg"]


def main_masterplan(src, outdir, date):
    mp = json.load(open(src))
    if not date:
        date = (mp.get("meta") or {}).get("date") or datetime.date.fromtimestamp(os.path.getmtime(src)).isoformat()
    os.makedirs(outdir, exist_ok=True)
    summary = {"masterplan": os.path.abspath(src), "outDir": os.path.abspath(outdir), "date": date, "files": [], "dxf": {}, "warnings": []}
    fps = site_footprints(src, mp.get("sites") or [])
    cl = hub_cluster(mp, fps)
    n = 2 if cl else 1
    site_plan(mp, src, outdir, date, summary, summary["warnings"], detail=cl[0] if cl else None, sheet=(1, n), fps=fps)
    if cl:
        site_plan(mp, src, outdir, date, summary, summary["warnings"], view=cl[0], sheet=(2, n), base="site-plan-detail-a",
                  size=summary["dxf"]["site-plan.dxf"]["sheet"], fps=fps)
        summary["detailA"] = {"sites": cl[1]}
    summary["footprints"] = {k_: {"model": v["model"], "anchor": v["anchor"], "sizeM": list(v["size"])} for k_, v in sorted(fps.items())}
    return finish(summary, outdir)


def finish(summary, outdir):
    """Top-level audit map (verify.py G3 reads summary['audit']), ok flag, cad-summary.json; prints the summary as the last line."""
    summary["audit"] = {n: {"errors": d["audit"]["errors"], "fixes": d["audit"]["fixes"]} for n, d in summary["dxf"].items()}
    summary["ok"] = all(d["audit"]["errors"] == 0 for d in summary["dxf"].values())
    summary["files"].append("cad-summary.json")
    with open(os.path.join(outdir, "cad-summary.json"), "w") as fh:
        json.dump(summary, fh, indent=1)
    print(json.dumps(summary))
    return 0 if summary["ok"] else 1


def main(argv):
    args = [a for a in argv[1:]]
    if len(args) < 2:
        print(__doc__)
        return 2
    review_path = args[args.index("--review") + 1] if "--review" in args else None
    date = args[args.index("--date") + 1] if "--date" in args else None
    if "--masterplan" in args:
        i = args.index("--masterplan")
        if len(args) < i + 3:
            print(__doc__)
            return 2
        return main_masterplan(args[i + 1], args[i + 2], date)
    src, outdir = args[0], args[1]
    lay = json.load(open(src))
    if not date:
        date = lay["meta"].get("date") or datetime.date.fromtimestamp(os.path.getmtime(src)).isoformat()
    os.makedirs(outdir, exist_ok=True)
    ctx = Ctx(lay, src, date)
    summary = {"layout": os.path.abspath(src), "outDir": os.path.abspath(outdir), "date": date, "files": [], "dxf": {}, "warnings": []}
    warnings = summary["warnings"]
    if ctx.stub_streams:
        warnings.append(f"flows reference streams missing from layout.streams (drawn in the PFD only): {', '.join(ctx.stub_streams)}")
    if ctx.designer_note:
        warnings.append(ctx.designer_note)
    only = set(args[args.index("--only") + 1].split(",")) if "--only" in args else None   # development aid: --only ga-L1,pfd
    ctx.ga_sheet = ga_scale(ctx)
    for fi, f in enumerate(lay["floors"]):
        if not only or f"ga-{f['id']}" in only:
            ga_sheet(ctx, fi, outdir, summary, warnings)
    if not only or "keyplan" in only:
        keyplan_sheet(ctx, outdir, summary, warnings)
    if (not only or "pfd" in only) and ctx.has_pfd:
        pfd_sheet(ctx, outdir, summary, warnings)
    if not only or "model" in only:
        model_3d(ctx, outdir, summary, warnings)
    review = json.load(open(review_path)) if review_path else None
    gp = os.path.join(outdir, "gates.json")
    gates = json.load(open(gp)) if os.path.exists(gp) else None
    review_html(ctx, outdir, summary, review, gates)
    summary["features"] = {**ctx.features, **({"pfd": summary["pfd"]} if summary.get("pfd") else {})}
    return finish(summary, outdir)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
