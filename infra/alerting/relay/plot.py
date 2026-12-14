"""Render a Discord-sized time series to PNG. The CLI accepts one JSON object on stdin."""
import io
import json
import math
import statistics
import sys
from datetime import datetime, timezone
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont


BG = "#18212c"
TEXT = "#f0f4f7"
MUTED = "#adbdcc"
GRID = "#3a4958"
COLORS = ("#62d5dd", "#ffc36f", "#ba9eff", "#93df94", "#ffa4c6", "#9cbbff")
LIMIT = "#ff9592"
WIDTH = 860


@lru_cache(maxsize=8)
def font(size, bold=False):
    try:
        return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", size)
    except OSError:
        return ImageFont.load_default(size=size)


def number(value):
    if abs(value) >= 1000000:
        return f"{value / 1000000:.2g}M"
    if abs(value) >= 1000:
        return f"{value / 1000:.3g}k"
    if value and abs(value) < 0.01:
        return f"{value:.1g}"
    return f"{value:,.2f}".rstrip("0").rstrip(".")


def finite(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


def fit(draw, text, face, width):
    text = " ".join(str(text).split())
    if draw.textlength(text, font=face) <= width:
        return text
    while text and draw.textlength(text + "…", font=face) > width:
        text = text[:-1]
    return text + "…"


def render_chart(title, unit, series, *, start=None, end=None, threshold=None, note=""):
    traces = [(name, sorted(((t, v) for t, v in points if finite(t)), key=lambda p: p[0]))
              for name, points in series[:len(COLORS)]]
    stamps = [t for _, points in traces for t, _ in points]
    if not finite(end):
        end = max(stamps, default=datetime.now(timezone.utc).timestamp())
    if not finite(start):
        start = min(stamps, default=end - 3600)
    if start >= end:
        start = end - 60
    traces = [(name, [(t, v) for t, v in pts if start <= t <= end]) for name, pts in traces]
    has_threshold = threshold is not None and finite(threshold[0])
    values = [v for _, pts in traces for _, v in pts if finite(v)]
    domain = values + ([threshold[0]] if has_threshold else [])
    low, high = min(domain, default=0), max(domain, default=1)
    if low == high:
        padding = max(abs(low) * 0.08, 1.0)
    else:
        padding = (high - low) * 0.08
    ymin = max(0, low - padding) if low >= 0 else low - padding
    ymax = high + padding
    entries = [(str(n), COLORS[i]) for i, (n, _) in enumerate(traces)]
    if has_threshold:
        entries.append((str(threshold[1]), LIMIT))
    legend_rows = (len(entries) + 1) // 2
    height = 304 + 31 * legend_rows + (34 if note else 0)
    img = Image.new("RGB", (WIDTH, height), BG)
    d = ImageDraw.Draw(img)
    axis = font(19)
    head = font(29, True)
    d.text((25, 15), fit(d, title, head, WIDTH - 50), font=head, fill=TEXT)
    d.text((25, 56), fit(d, unit, axis, WIDTH - 50), font=axis, fill=MUTED)
    left, right, top, bottom = 95, WIDTH - 37, 99, 244
    def x(t):
        return left + (right - left) * (t - start) / (end - start)
    def y(v):
        return bottom - (bottom - top) * (v - ymin) / (ymax - ymin)

    for i in range(4):
        value = ymin + i * (ymax - ymin) / 3
        yy = y(value)
        d.line((left, yy, right, yy), fill=GRID)
        d.text((left - 11, yy), number(value), font=axis, fill=MUTED, anchor="rm")
    tick_format = "%b %d" if end-start >= 3*86400 else "%H:%M"
    for i in range(5):
        t = start + i * (end - start) / 4
        label = datetime.fromtimestamp(t, timezone.utc).strftime(tick_format)
        d.text((x(t), bottom + 9), label, font=axis, fill=MUTED, anchor="mt")
    d.text((25, bottom + 9), "UTC", font=axis, fill=MUTED)
    for i, (_, pts) in enumerate(traces):
        gaps = [b[0] - a[0] for a, b in zip(pts, pts[1:]) if b[0] > a[0]]
        gap_limit = 2.5 * statistics.median(gaps) if len(gaps) >= 3 else math.inf
        last = None
        for t, v in pts:
            if not finite(v):
                last = None
                continue
            pos = (x(t), y(v))
            if last and t-last[0] <= gap_limit:
                d.line([last[1], pos], fill=COLORS[i], width=4)
            else:
                d.circle(pos, radius=2.5, fill=COLORS[i])
            last = (t, pos)
    if has_threshold:
        yy = y(threshold[0])
        for xx in range(left, right, 18):
            d.line((xx, yy, min(xx + 9, right), yy), fill=LIMIT, width=2)
    if not values:
        message = "No samples in this window"
        w = d.textlength(message, font=axis)
        mid = (left + right) / 2
        d.rectangle((mid-w/2-10, 153, mid+w/2+10, 187), fill=BG)
        d.text((mid, 169), message, font=axis, fill=TEXT, anchor="mm")
    for i, (label, color) in enumerate(entries):
        lx, ly = 27 + (WIDTH // 2) * (i % 2), 282 + 31 * (i // 2)
        d.line((lx, ly + 12, lx + 23, ly + 12), fill=color, width=4)
        d.text((lx + 31, ly), fit(d, label, axis, WIDTH // 2 - 67), font=axis, fill=TEXT)
    if note:
        d.text((25, height-36), fit(d, note, axis, WIDTH - 50), font=axis, fill=MUTED)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


if __name__ == "__main__":
    sys.stdout.buffer.write(render_chart(**json.load(sys.stdin)))
