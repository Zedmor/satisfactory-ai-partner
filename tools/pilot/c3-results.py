"""Render one completed C3 duty test, preserving the distinction between counts and rates."""
import datetime as dt
import json
from pathlib import Path
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

data = json.loads(Path(sys.argv[1]).read_text())
rows, summary = data['rows'], data['summary']
start = rows[0]
t = [r['play']-start['play'] for r in rows]
q = [r['sent']-start['sent'] for r in rows]
assert t[-1] == summary['playSeconds'] and q[-1] == summary['delivered'] and t[-1] > 0
date = dt.datetime.fromtimestamp(start['at'],dt.timezone.utc).strftime('%d %b %Y   /   %H:%M UTC')
fig,axes = plt.subplots(3,1,figsize=(12,8),sharex=True,facecolor='#091826')
fig.subplots_adjust(left=.09,right=.77,bottom=.11,top=.785,hspace=.58)
fig.text(.08,.92,'C3   /   First dispatch test',color='white',weight='bold',fontsize=23)
fig.text(.08,.863,f'{date}    /    {len(rows)} samples    /    {t[-1]} seconds of play',color='#a6c2d8',fontsize=13)
for index,(ax,series,title,color,label,ref) in enumerate([
    (axes[0],q,'Modular frames received by the heavy frame manufacturer','#54e2b5',
     f'{q[-1]} delivered\n{q[-1]*60/t[-1]:.2f} per min',4),
    (axes[1],[r['heavyRate'] for r in rows],'Heavy modular frames per minute from all sources','#66bcff',
     f"{summary['heavyRateLast']:.2f} per min\nat end",2),
    (axes[2],[r['reserveMW'] for r in rows],'Circuit 3 spare generation at each reading','#ffc26b',
     f"{summary['minReserveMW']:.0f} MW\nminimum",None)]):
    ax.set_facecolor('#091826')
    ax.set_title(title,loc='left',fontsize=12,color='white',weight='bold',pad=10)
    ax.plot(t,series,color=color,lw=2.8,drawstyle='steps-post' if index==0 else 'default')
    ax.plot(t,series,'.',color=color)
    if ref:
        target = [v*ref/60 for v in t] if index==0 else [ref]*len(t)
        ax.plot(t,target,'--',color='#91aec4',lw=1.3)
        ax.text(1.04,.94,f'Design {ref}/min',transform=ax.transAxes,color='#a6c2d8',fontsize=10)
    ax.set_ylim(bottom=0)
    ax.set_xlim(0,t[-1])
    ax.spines[:].set_visible(False)
    ax.grid(axis='y',alpha=.17)
    ax.tick_params(colors='#a6c2d8')
    ax.text(1.04,.35,label,transform=ax.transAxes,color=color,fontsize=14,weight='bold')
axes[-1].set_xlabel('Elapsed game seconds',color='#a6c2d8',labelpad=8)
fig.savefig(Path(sys.argv[1]).with_name('c3-results.png'),dpi=145)
