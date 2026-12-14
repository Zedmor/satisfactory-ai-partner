"""Show the N3 source trial separately from hall deliveries."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
p=Path(__file__).resolve().parents[1]/'planner/runs/n3/commission'
rows=[json.loads(s)for s in (p/'water-test.jsonl').read_text().splitlines()]
w=json.loads((p/'water-asbuilt.json').read_text())
end=json.loads((p/'water-full.json').read_text())
assert len(rows)==w['samples'] and end['outlet']['production'][0]['Amount']==w['fill']
ink,teal,amber,muted='#f4f7fb','#47e2c0','#ffbc59','#bed3e3'
fig=plt.figure(figsize=(14,7),facecolor='#0b1926')
def label(x,y,s,n=14,c=ink):fig.text(x,y,s,color=c,weight='bold',size=n)
label(.05,.90,'N3    /    Water well commissioning',25)
label(.05,.819,'Core 13     •     Pure outlet 81     •     Circuit 3     •     25% clock     •     24 MW',16,teal)
t=[v['at']-rows[0]['at'] for v in rows]
for i,(name,x,y,units,clr)in enumerate([
    ('Outlet tank',t+[end['time']-rows[0]['at']],[r['water'] for r in rows]+[w['fill']],'m³',teal),
    ('Grid reserve',t,[r['reserve']for r in rows],'MW',amber)]):
    a=fig.add_axes([.082+.476*i,.344,.384,.346],facecolor='#12293b')
    label(.082+.476*i,.726,name+'   /   '+units,14,clr)
    a.plot(x,y,lw=2.6,c=clr,marker='o',ms=4)
    a.tick_params(colors=muted)
    a.set_ylim(0,max(y)*1.12)
    a.set_xlabel('Real seconds from first sample',color=muted,size=12)
    a.grid(color='#416073',alpha=.5)
label(.05,.181,f"{w['rate']:.1f} m³/min reported during fill     •     12 m³/min planned     •     {w['spare']:.0f} MW minimum sampled reserve",15)
label(.05,.101,'50 m³ stored locally. The pipe to the hall is still open. Confirm flow at the Blender after installation.',13,amber)
fig.savefig(p/'N3-duty.png',dpi=130)
