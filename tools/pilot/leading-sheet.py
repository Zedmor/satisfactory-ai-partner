"""Chart verified HUB withdrawals from the real Pioneer inventory ledger."""
from pathlib import Path
import json
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import PercentFormatter

base = Path(__file__).resolve().parents[1]/'planner/runs/e1/commission'
record = json.loads((base/'Schematic_8-4_C.json').read_text())
rows = [json.loads(r) for r in (base/'hub-ledger.jsonl').read_text().splitlines()]
rows = [r for r in rows if record['start'] <= r['time'] <= record['paid']]
assert all(r['active']==record['milestone'] and r['docked'] for r in rows)
ink, gray, sea, blue, amber = "#edf7ff","#a2bed3","#51e1be","#76baff","#ffbd61"
fig = plt.figure(figsize=(13,6.8),facecolor='#0a1928')
def label(x,y,s,size=13,c=ink):
    fig.text(x,y,s,color=c,fontsize=size,weight='bold')
label(.054,.9,'Leading-Edge Production',25)
label(.765,.91,'TIER 8    /    UNLOCKED',13,sea)
label(.055,.815,'HUB payments    •    Share of each requirement delivered',14,gray)
ax = fig.add_axes([.101,.25,.5,.50],facecolor='#122d41')
for i,(k,color,name) in enumerate([('Desc_ModularFrameFused_C',sea,'Fused Modular Frames'),('Desc_ComputerSuper_C',blue,'Supercomputers'),('Desc_SteelPipe_C',amber,'Steel Pipes')]):
    n=record['debits'][k]
    assert all(r['left'][k]==r['bag'].get(k,0) for r in rows)
    xy=[(r['time']-record['start'],1-r['left'][k]/n) for r in rows]
    assert xy[0][1]==0 and xy[-1][1]==1
    ax.step(*zip(*xy),where='post',color=color,lw=2.6)
    ax.scatter(*zip(*(q for p,q in zip(xy,xy[1:]) if q[1]>p[1])),color=color,s=35,zorder=4)
    label(.65,.695-i*.17,name,14,color)
    label(.65,.635-i*.17,f'{n:,} of {n:,} paid',16)
ax.set_ylim(-.06,1.09)
ax.yaxis.set_major_formatter(PercentFormatter(1))
ax.tick_params(colors=gray,labelsize=11)
ax.set_xlabel("Seconds from first inventory check",color=gray,fontsize=12)
ax.grid(color=gray,alpha=.15)
ax.spines[:].set_visible(False)
label(.055,.077,'Recipes confirmed     /     '+'     •     '.join(record['recipes'].values()),14,sea)
fig.savefig(base/'leading-receipt.png',dpi=125)
