"""Plot actual commissioning observations including elapsed time between samples."""
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import json
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt, dates

root=Path(__file__).resolve().parents[1]/'planner/runs/n3/commission'
rows=[json.loads(s) for s in (root/'commissioning.jsonl').read_text().splitlines()]
tz=ZoneInfo("America/Los_Angeles")
times=[datetime.fromtimestamp(r["t"],tz) for r in rows]
assert times==sorted(times) and len(times)>3
fig,axes=plt.subplots(2,2,figsize=(14,8),facecolor="#0b1926")
fig.subplots_adjust(left=.065,right=.97,top=.765,bottom=.10,hspace=.58,wspace=.17)
ink,muted,teal,blue,amber="#f2f7fc","#bdcfdf","#4de1bd","#72caff","#ffbc62"
fig.text(.062,.91,"North works    /    Production startup",color=ink,fontsize=25,weight="bold")
fig.text(.063,.85, times[-1].strftime("%d %b %Y   •   Pacific time")+"     /     Sampled in game     /     Rates per factory minute",color=muted,fontsize=14)
for ax,(title,values,color,limit) in zip(axes.flat,[
    ("Cooling systems per minute",[r["machines"]["Cooling System"][1] for r in rows],teal,2.4),
    ("Cooling systems in dispatch",[r["stock"]["Cooling System"] for r in rows],blue,None),
    ("Fused frames in dispatch",[r["stock"]["Fused Modular Frame"] for r in rows],teal,100),
    ("West battery charge (%)",[r["power"]["8"][2] for r in rows],amber,95)]):
    ax.set_facecolor("#12293b")
    ax.plot(times,values,color=color,marker="o",ms=4,lw=2)
    if limit:
        ax.axhline(limit,ls="--",lw=1,color=muted)
        ax.set_ylim(top=max(max(values),limit)*1.08)
    if min(values)==0:ax.set_ylim(bottom=-max(values)*.03)
    ax.set_title(title,loc="left",color=ink,fontsize=14,pad=12)
    ax.set_title(str(values[-1]),loc="right",color=color,fontsize=17,weight="bold",pad=12)
    ax.xaxis.set_major_formatter(dates.DateFormatter("%H:%M",tz=tz))
    ax.xaxis.set_major_locator(dates.AutoDateLocator(minticks=4,maxticks=6,tz=tz))
    ax.tick_params(colors=muted,labelsize=11)
    ax.grid(color="#416073",alpha=.45)
    for sp in ax.spines.values():sp.set_visible(False)
fig.text(.062,.025,"Dashed lines show design rate (2.4/min), research stock (100 frames) and engine staging threshold (95%).",color=muted,fontsize=11)
fig.savefig(root/"N3-startup.png",dpi=120)
