"""Draw actual dispatch counts from commissioning samples and HUB debits."""
from pathlib import Path
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

runs = Path(__file__).resolve().parents[1] / "planner/runs"
folder = runs/"c6-powder/commission"
tech = json.loads((runs/"e1/commission/Schematic_8-5_C.json").read_text())
assert tech["milestone"]=="Schematic_8-5_C" and "Recipe_CopperDust_C" in tech["recipes"]
rows = [json.loads(v) for v in (folder/"powder-commission.jsonl").read_text().splitlines()]
assert all(r["id"]=="Build_StorageContainerMk2_C_2147230557" and r["grid"]==3 for r in rows)
x = [(r["at"]-rows[0]["at"])/60 for r in rows]
y = [r["stored"] for r in rows]
assert len(rows)>=5 and all(a<b for a,b in zip(x,x[1:])) and all(a<=b for a,b in zip(y,y[1:]))
rate = (y[-1]-y[0])/x[-1]
fig=plt.figure(figsize=(11,6.65),facecolor="#f5f8fa")
ax=fig.add_axes([.11,.22,.81,.51])
ax.set_axisbelow(True)
ax.grid(color="#dae5e9")
ax.plot(x,[y[0]+40*t for t in x],color="#b44b10",ls="--",lw=2,label="40/min target")
ax.plot(x,y,color="#007564",lw=3.4,marker="o",label="ST-102 count")
ax.set(xlabel="Minutes since first sample",ylabel="Copper Powder in storage",ylim=(0,None))
ax.legend(frameon=False,loc="upper left")
for side in ax.spines.values():side.set_color("#a6bac4")
fig.text(.08,.91,"C6    /    DISPATCH TEST     •     CIRCUIT 3",color="#007564",size=14,weight="bold")
fig.text(.08,.80,f"{y[-1]-y[0]} units received in {x[-1]:.1f} min",size=25,color="#102d40",weight="bold")
fig.text(.92,.80,f"{rate:.1f} / min",size=20,color="#007564",weight="bold",ha="right")
fig.text(.09,.058,"Particle Enrichment paid in full    •    50 Turbo Motors    /    100 Fused Frames    /    200 Cooling Systems    /    2,500 Quickwire",size=11,color="#345267")
fig.savefig(folder/"C6-dispatch.png",dpi=140)
print(rate,y[-1])
