"""Plot only elevator credits from this world's dated Foreman log and save."""

import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt

src = Path(__file__).resolve().parents[1] / "planner/runs/e1/commission"
receipt = json.loads((src / "elevator-paid.json").read_text())
cutoff = datetime.fromisoformat(receipt["saved"]).timestamp()
db = sqlite3.connect(
    (Path.home() / ".local/share/satisfactory-pilot/jobs/jobs.sqlite").as_uri()
    + "?mode=ro",
    uri=True,
)
zone = ZoneInfo("America/Los_Angeles")
ink, blue, amber, mint = "#f0f5fa", "#b3cede", "#ffb958", "#60e5bd"
fig, ax = plt.subplots(figsize=(12, 7), facecolor="#0b1926")
fig.subplots_adjust(left=0.09, bottom=0.18, top=0.74, right=0.94)
ax.set_facecolor("#10283a")
ax.tick_params(colors=blue, labelsize=11)
ax.spines[:].set_visible(False)
ax.grid(color="#54708a", alpha=0.3)
fig.text(
    0.08, 0.91, "E1    /    Two orders delivered", size=24, weight="bold", color=ink
)
fig.text(0.08, 0.847, "Assembly Director Systems", size=15, weight="bold", color=amber)
fig.text(0.5, 0.847, "Magnetic Field Generators", size=15, weight="bold", color=mint)
start = datetime(2026, 12, 12, tzinfo=zone)
for job, tag, part, x, col in [
    ("p4-ads", "ADS", "7", 0.08, amber),
    ("p4-mfg", "MFG", "6", 0.5, mint),
]:
    assert receipt["paid"][part] == receipt["target"][part] == 500
    events = []
    for ts, note in db.execute(
        "select at,note from events where job=? and at between ? and ? order by at,rowid",
        (job, start.timestamp(), cutoff),
    ):
        match = re.fullmatch(f"North {tag} shipment accepted at ([0-9]+)/500", note)
        if match:
            events.append((datetime.fromtimestamp(ts, zone), int(match.group(1))))
    assert events and events[-1][1] == 500
    fig.text(
        x,
        0.798,
        "500 / 500    •    " + events[-1][0].strftime("%b %d, %H:%M %Z"),
        color=ink,
        size=13,
    )
    # Receipt dots leave interruptions and earlier save loads visible.
    ax.scatter([p[0] for p in events], [p[1] for p in events], s=10, c=col)
    ax.scatter(*events[-1], color=col, s=75)
    print(tag, len(events), events[-1])
db.close()
ax.set_ylabel("Accepted by elevator", size=13, color=ink)
ax.set_ylim(-12, 530)
ax.xaxis.set_major_locator(mdates.HourLocator(byhour=range(0, 24, 4), tz=zone))
ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d\n%H:%M", tz=zone))
fig.text(
    0.09,
    0.045,
    "Pacific time    •    Points show confirmed freight receipts. Gaps indicate periods without new receipts.",
    color=blue,
    size=12,
)
fig.savefig(src / "E1-deliveries.png", dpi=145)
