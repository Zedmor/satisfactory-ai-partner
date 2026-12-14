"""Rough 3D preview of a parsed blueprint (JSON from `node inspect.mjs <dir> --dump`).
Usage: python3 -I render.py <bp.json> <out.png> [title]
Buildings are drawn as oriented, shaded boxes, sized per class. All faces go into one depth-sorted collection.
Sign text is drawn as labels."""
import json, math, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import to_rgb
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

# class key -> (size_x, size_y, size_z) in metres, pivot ('c' centre, 'b' bottom), colour, alpha
SIZES = [
    ("Foundation_Concrete_8x1", (8, 8, 1), "c", "#8d8f93", 1),
    ("Foundation_Asphalt_8x1", (8, 8, 1), "c", "#3a3b3e", 1),
    ("Wall_Concrete_8x4_Window_01", (8, 0.5, 4), "b", "#a9cde3", 0.45),
    ("Wall_Concrete_8x4_Window_04", (8, 0.5, 4), "b", "#9fc3d9", 0.4),
    ("Wall_Concrete_Gate_8x4", (8, 0.5, 4), "b", "#c9cbce", 0.55),
    ("Wall_8x4_02", (8, 0.5, 4), "b", "#e8e4da", 1),
    ("Wall_Concrete_8x4", (8, 0.5, 4), "b", "#b9bbbe", 1),
    ("Wall_Orange_8x1", (8, 0.5, 1), "b", "#f28c28", 1),
    ("Wall_Concrete_8x1", (8, 0.5, 1), "b", "#a7a9ac", 1),
    ("SteelWall_8x1", (8, 0.5, 1), "b", "#4a4f57", 1),
    ("StandaloneWidgetSign_SmallVeryWide", (4, 0.15, 1), "c", None, 1),
    ("FoundryMk1", (10, 9, 8.5), "b", "#a0522d", 1),
    ("Flat_Frame", (8, 8, 0.3), "c", "#6b6f75", 1),
    ("Beam_Painted", (0.5, 0.5, 9), "b", "#e0b020", 1),
    ("Beam_Connector", (0.6, 0.6, 0.6), "c", "#e0b020", 1),
    ("ConveyorAttachment", (2, 2, 1.5), "b", "#3b6ea5", 1),
    ("ConveyorLift", (1.2, 1.2, 3), "b", "#3b6ea5", 1),
    ("FoundationPassthrough", (2, 2, 1), "c", "#555555", 1),
    ("PowerPole", (0.6, 0.6, 1.0), "b", "#333333", 1),
]
LIGHT = (0.35, -0.55, 0.75)

def spec(cls):
    for key, size, pivot, col, a in SIZES:
        if key in cls:
            return size, pivot, col, a
    return None

def yaw_of(q):
    return 2 * math.atan2(q["z"], q["w"])

def box(cx, cy, cz, sx, sy, sz, yaw, pivot):
    hx, hy = sx / 2, sy / 2
    z0 = cz - sz / 2 if pivot == "c" else cz
    z1 = z0 + sz
    c, s = math.cos(yaw), math.sin(yaw)
    pts = [(cx + x * c - y * s, cy + x * s + y * c) for x, y in [(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)]]
    b = [(x, y, z0) for x, y in pts]; t = [(x, y, z1) for x, y in pts]
    return [b[::-1], t] + [[b[i], b[(i + 1) % 4], t[(i + 1) % 4], t[i]] for i in range(4)]

def shade(face, rgb):
    (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = face[0], face[1], face[2]
    ux, uy, uz = x1 - x0, y1 - y0, z1 - z0; vx, vy, vz = x2 - x0, y2 - y0, z2 - z0
    nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
    n = math.sqrt(nx * nx + ny * ny + nz * nz) or 1
    d = abs(nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2]) / n
    k = 0.55 + 0.45 * d
    return tuple(min(1, ch * k) for ch in rgb)

def sign_info(o):
    p = o["properties"]
    try:
        v = p["mForegroundColor"]["value"]; fg = (v["r"], v["g"], v["b"])
    except Exception:
        fg = (0.1, 0.9, 0.8)
    try:
        v = p["mBackgroundColor"]["value"]; bg = (v["r"], v["g"], v["b"])
    except Exception:
        bg = (0.05, 0.05, 0.05)
    texts = {}
    for e in p.get("mPrefabTextElementSaveData", {}).get("values", []):
        texts[e["properties"]["ElementName"]["value"]] = e["properties"]["Text"]["value"]
    return fg, bg, texts.get("Name", ""), texts.get("Label", "")

def main(src, out, title=""):
    objs = json.load(open(src))["objects"]
    polys, colors, signs = [], [], []
    for o in objs:
        if o.get("type") != "SaveEntity" or "transform" not in o:
            continue
        cls = o["typePath"].split(".")[-1]
        sp = spec(cls)
        if not sp:
            continue
        (sx, sy, sz), pivot, col, alpha = sp
        if "Beam_Painted" in cls and "mLength" in o["properties"]:
            sz = o["properties"]["mLength"]["value"] / 100
        t = o["transform"]["translation"]
        if "WidgetSign" in cls:
            fg, bg, name, label = sign_info(o)
            col = bg
            signs.append((t["x"] / 100, t["y"] / 100 + 0.3, t["z"] / 100, name, label, fg))
        rgb = to_rgb(col)
        for f in box(t["x"] / 100, t["y"] / 100, t["z"] / 100, sx, sy, sz, yaw_of(o["transform"]["rotation"]), pivot):
            polys.append(f); colors.append((*shade(f, rgb), alpha))
    fig = plt.figure(figsize=(16, 7), dpi=110)
    views = [(20, 55, "isometric (front-right)"), (4, 90, "front elevation (entrance, belt side)"), (24, -125, "isometric (back-left)")]
    for i, (elev, azim, label) in enumerate(views):
        ax = fig.add_subplot(1, 3, i + 1, projection="3d")
        ax.add_collection3d(Poly3DCollection(polys, facecolors=colors, edgecolor=(0, 0, 0, 0.25), linewidths=0.2))
        if azim > 0:
            for x, y, z, name, label_, fg in signs:
                ax.text(x, y + 0.5, z, f"{name}\n{label_}" if label_ else name, color=fg, fontsize=6.5, ha="center", va="center",
                        fontweight="bold", zorder=10, bbox=dict(facecolor="black", edgecolor="none", pad=1, alpha=0.6))
        ax.set_xlim(-20, 20); ax.set_ylim(-20, 20); ax.set_zlim(-2, 18)
        ax.set_box_aspect((40, 40, 20)); ax.view_init(elev=elev, azim=azim)
        ax.set_title(label, fontsize=9); ax.set_axis_off()
    fig.suptitle(title, fontsize=11)
    plt.tight_layout(); plt.savefig(out, facecolor="white"); print("wrote", out)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else "")
