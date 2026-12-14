"""Draw the Phase 4 engine transfer receipts and measured commissioning load."""

import json
from pathlib import Path
from statistics import mean

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[1] / "planner/runs/propulsion/commission"
receipts = [json.loads(path.read_text())["result"] for path in sorted(root.glob("*-stage.json"))]
assert len(receipts) == 2 and len({r["source"] for r in receipts}) == 2
assert all(r["destination"].endswith("_2147417352") and r["moved"] == 50 for r in receipts)
grid = json.loads((root / "grid-1797139037.json").read_text())
time = [r["time"] - grid[0]["time"] for r in grid]
spare = [r["spare"] for r in grid]
white, gray, amber, teal = "#effaff", "#afc8df", "#ffbf62", "#50e9cd"
fig = plt.figure(figsize=(15, 9), facecolor="#0b1926")


def text(x, y, s, c=white, size=13):
    fig.text(x, y, s, color=c, fontsize=size, weight="bold" if c != gray else "normal")


text(.05, .915, "Phase 4   /   Modular Engine staging", size=26)
text(.735, .92, "STARTUP   •   12 DEC 2026", amber)
text(.05, .831, "100 / 625 engines staged", teal, 21)
text(.51, .831, "1 engine / min combined", teal, 21)
text(.05, .775, "First two inventory transfers   •   16% of order", gray)
text(.51, .775, "Both manufacturers at 50%   •   22 MW each", gray)
text(.05, .68, "MANUFACTURERS", size=12)
text(.49, .68, "STAGING BIN", size=12)
for r, y in zip(receipts, [.606, .532]):
    text(.05, y, r["source"].split("_")[-1], gray, 15)
    text(.211, y, f"– – –    {r['moved']} engines    – – – →", teal, 15)
text(.49, .606, "2147417352   /   (650, −662, 123 m)", size=15)
text(.49, .532, "Dashed arrows show managed inventory moves.", gray)
text(.05, .452, "Original belts still merge at 2147435212 and run to Elevator input 6. The elevator needs finished rockets.", gray)
text(.05, .365, "CIRCUIT 8   /   SPARE MW", size=12)
ax = fig.add_axes([.065, .116, .536, .202], facecolor="#102836")
ax.tick_params(colors=gray)
ax.plot(time, spare, color=teal)
ax.axhline(0, color=amber, lw=1)
ax.scatter(time[spare.index(min(spare))], min(spare), color=amber, zorder=3)
ax.set_xlabel("Seconds since both lines started sampling", color=gray)
ax.grid(alpha=.12)
text(.635, .292, f"Average reserve    {mean(spare):.0f} MW", teal, 15)
text(.635, .230, f"Lowest reserve    {min(spare):.1f} MW", amber, 15)
text(.635, .161, "Battery supplied a brief deficit.", gray)
text(.635, .105, "Hold both clocks at 50%.")
fig.savefig(root / "engines.png", dpi=135)
