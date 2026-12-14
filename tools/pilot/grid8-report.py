"""Plot the independent Circuit 8 windows. Input is FRM telemetry in time order."""
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from statistics import mean

root=Path(__file__).resolve().parents[1]/'planner/runs/r1'
def read(file):
    return [json.loads(line) for line in (root/file).read_text().splitlines()]

before=[sum(g['mw'] for g in r['gens'] if g['c']==8)
        for r in read('grid-g3.jsonl')]
after=read('grid8.jsonl')
capacity=[sum(r['mw'].values()) for r in after]
seconds=[r['at']-after[0]['at'] for r in after]
teal='#29dbb2'
amber='#ffbc64'
paper='#e2eef7'
muted='#a6bdd0'
fig,axes=plt.subplots(2,1,figsize=(12,7),facecolor='#101e2d')
fig.subplots_adjust(left=.1,right=.95,bottom=.15,top=.79,hspace=.72)
fig.text(.065,.91,'Circuit 8    /    Available coal power',fontsize=24,weight='bold',color=paper)
fig.text(.065,.85,'Each point is one reading. The two windows use different intervals.',fontsize=15,color=muted)
for ax,ys,xs,ink,title in [
    (axes[0],before,range(len(before)),amber,'Before   •   7 s intervals'),
    (axes[1],capacity,range(len(after)),teal,'Balanced   •   4 s intervals')]:
    ax.set_facecolor('#101e2d')
    ax.set_ylim(425,625)
    ax.set_yticks([450,517.5,600],['450','517.5','600'])
    ax.tick_params(axis='both',colors=muted,labelsize=15,length=0,pad=8)
    ax.spines[:].set_visible(False)
    ax.grid(axis='y',color='#425366',lw=1)
    ax.set_title(title,loc='left',fontsize=17,color=paper,weight='bold',pad=9)
    ax.set_title(f'{min(ys):g}–{max(ys):g} MW' if min(ys)!=max(ys) else f'{max(ys):g} MW',loc='right',fontsize=18,color=ink,weight='bold',pad=9)
    ax.plot(xs,ys,marker='o',lw=2.5,ms=6,color=ink)
    ax.set_xticks([])
    ax.set_ylabel('MW',color=muted,fontsize=14)
fig.text(.065,.055,f'Lowest reading   {min(before):g} → {min(capacity):g} MW      /      Average   {mean(before):.1f} → {mean(capacity):.1f} MW',fontsize=17,color=paper,weight='bold')
fig.savefig(root/'commission/grid8.png',dpi=135)
print('Samples',len(after),'seconds',round(seconds[-1]),'before',min(before),mean(before),max(before),
      'after',min(capacity),mean(capacity),max(capacity),'min spare',min(r['spare'] for r in after),
      'battery',min(r['battery'] for r in after))
for k in ['0506','6764']:
    print(k,'initial and final five averages',*[round(mean(r['water'][k] for r in t),3) for t in [after[:5],after[-5:]]])
if len(after)>=26:
    assert all(not r['fuse'] and len(r['mw'])==8 and min(r['mw'].values())>0 and abs(sum(r['mw'].values())-517.5)<.01 for r in after)
    for k in ['0506','6764']:
        assert mean(r['water'][k] for r in after[-5:])>mean(r['water'][k] for r in after[:5])
