"""Plot connected load and grid response together, from real FRM samples."""
from pathlib import Path
import json
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

base=Path(__file__).resolve().parents[1]/"planner/runs/c8-accelerator/commission"
records=[json.loads(s) for s in (base/'duty.jsonl').read_text().splitlines()]
records=records[next(i for i,r in enumerate(records) if r['c8']['active']):]
end=next((i for i in range(1,len(records))
          if records[i-1]["c8"]["mw"]>290 and records[i]["c8"]["mw"]<130),None)
records=records[:end]
t=[(v['at']-records[0]['at'])/60 for v in records]
load=[v['c8']['mw'] for v in records]
spare=[v['spare'] for v in records]
test=base/'match-duty.json'
match=[]
if test.exists() and json.loads(test.read_text())['pass']:
    match=[json.loads(s) for s in test.with_suffix('.jsonl').read_text().splitlines()]
    assert len(match)==json.loads(test.read_text())['readings']
    assert all(v['c8']['active'] and abs(v['c8']['speed']-40)<.01 for v in match)
trial=base/'campaign-duty.json'
campaign=[]
if trial.exists() and json.loads(trial.read_text())['pass']:
    campaign=[json.loads(s) for s in trial.with_suffix('.jsonl').read_text().splitlines()]
    assert len(campaign)==json.loads(trial.read_text())['readings']
    assert all(v['c8']['active'] and abs(v['c8']['speed']-42)<.01 for v in campaign)
captures=records+match+campaign
battery=min(v['battery'] for v in captures)
fig,ax=plt.subplots(2,1,figsize=(11,7),sharex=True,facecolor='#101d2a')
fig.subplots_adjust(left=.11,bottom=.16,top=.82,right=.96,hspace=.23)
fig.text(.065,.92,'C8   /   Accelerator commissioning',fontsize=21,weight='bold',c='white')
fig.text(.065,.865,f"Circuit 3     •     {len(captures)} live readings     •     Battery low {battery:.1f}%     •     Trips observed {sum(int(v['trip']) for v in captures)}",color='#a9c9de',size=13)
for a,values,color,text,limit in [(ax[0],load,'#ffb869','Accelerator load',400),(ax[1],spare,'#5cdac1','Grid spare after load',1600)]:
    if match:
        tm=[(v['at']-match[0]['at'])/60 for v in match]
        other=[v['c8']['mw'] if a is ax[0] else v['spare'] for v in match]
        a.plot(tm,other,color='#eaf6ff',lw=2.2,label='40%')
        limit=max(limit,max(other)*1.34)
    if campaign:
        tc=[(v['at']-campaign[0]['at'])/60 for v in campaign]
        boosted=[v['c8']['mw'] if a is ax[0] else v['spare'] for v in campaign]
        a.plot(tc,boosted,color='#c399ff',lw=2,label='42% + G6')
        limit=max(limit,max(boosted)*1.47)
    a.set_facecolor('#122333')
    a.spines[:].set_visible(False)
    a.tick_params(colors='#bed2de',labelsize=12)
    a.set_xlim(0,max(1,t[-1]))
    a.set_ylim(min(0,min(values)),max(limit,max(values)*1.2))
    a.yaxis.set_major_locator(MaxNLocator(nbins=4))
    a.set_ylabel('MW',color='#d1e1f0',size=13)
    a.grid(axis='y',color='#657d91',alpha=.27)
    a.fill_between(t,values,color=color,alpha=.14)
    a.plot(t,values,color=color,lw=2.4,label="30%")
    handles,labels=a.get_legend_handles_labels()
    a.legend(handles[-1:]+handles[:-1],labels[-1:]+labels[:-1],loc="upper right",ncol=3,labelcolor="white",facecolor="#122333",edgecolor="none",fontsize=10)
    label=f'peak {max(values):.0f} MW' if a is ax[0] else f'low {min(values):.0f} MW'
    if match:
        label+=' / %.0f MW'%(max(other) if a is ax[0] else min(other))
    if campaign:
        label+=' / %.0f MW'%(max(boosted) if a is ax[0] else min(boosted))
    a.text(.02,.88,f'{text}    /    {label}',color=color,transform=a.transAxes,size=12,weight='bold',bbox=dict(fc='#122333',alpha=.82,ec='none'))
ax[1].set_xlabel('Elapsed minutes from first active sample',color='#d1e1f0',size=13)
fig.text(.11,.032,'Live machine and grid samples     •     Maximum interval %.1f s     •     No interpolation across saved sessions' % max(b['at']-a['at'] for run in (records,match,campaign) for a,b in zip(run,run[1:])),c='#9db2c4',size=10)
fig.savefig(base/'C8-curve.png',dpi=144)
