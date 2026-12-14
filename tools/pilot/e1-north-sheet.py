"""E1 north as-built. CAD in metres, X east and Y north."""
from pathlib import Path
import json,ezdxf
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle
root=Path(__file__).resolve().parents[1]/'planner/runs/e1'
def read(key):return json.loads((root/'commission'/f'{key}.json').read_text())
d=read('dock')
assert abs(read('e1-asbuilt')['north']['metres']-d['length'])<.01
out=root/'production/F-E1/cad'
cad=ezdxf.new('R2010',setup=True);cad.units=6
m=cad.modelspace()
ink='#e4eff8';blue='#58cec6';yellow='#ffc264';grey='#6591b5'
fig,axs=plt.subplots(1,2,figsize=(14,8),facecolor='#0d1c29')
fig.subplots_adjust(left=.065,bottom=.19,top=.83,right=.98,wspace=.18)
for ax,title in zip(axs,['A   /   North up     •     X east, Y south','B   /   Looking east     •     Y south, Z up']):
 ax.set_title(title,color=ink,loc='left',pad=12)
 ax.set_facecolor('#112638');ax.tick_params(colors=ink)
 ax.grid(alpha=.1);ax.set_aspect('equal')
 for s in ax.spines.values():s.set_color('#325167')
axs[0].set(xlim=(696,717),ylim=(-921,-940))
axs[1].set(xlim=(-941,-920),ylim=(91,110))
for i,k in enumerate(['STRUCTURE','BIN','DISPATCH','EXISTING']):cad.layers.add(k,color=[5,3,2,8][i])
def line(key,pts,color,lw):
 m.add_polyline3d([(x,-y,z)for x,y,z in pts],dxfattribs={'layer':key})
 for i,ax in enumerate(axs):ax.plot(*zip(*[p[i:i+2] for p in pts]),color=color,lw=lw)
def box(k,xyz,w,l,h,color):
 x,y,z=xyz
 p={'layer':k}
 for v in [z,z+h]:
  m.add_polyline3d([(x+a*w/2,-y+b*l/2,v)for a,b in [(-1,-1),(1,-1),(1,1),(-1,1),(-1,-1)]],dxfattribs=p)
 for a in [-1,1]:
  for b in [-1,1]:m.add_line((x+a*w/2,-y+b*l/2,z),(x+a*w/2,-y+b*l/2,z+h),dxfattribs=p)
 for ax,pos,u,v in [(axs[0],(x-w/2,y-l/2),w,l),(axs[1],(y-l/2,z),l,h)]:
  ax.add_patch(Rectangle(pos,u,v,fc=color+'38',ec=color))
x,y,z=d['deck']
box('STRUCTURE',[x,y,z-1],8,8,1,grey)
box('STRUCTURE',d['pads'][0]['center'],4,4,2,grey)
for e in d['members']:line('STRUCTURE',[e['p'],e['q']],grey,3)
box('BIN',d['deck'],5,8,4,blue)
for run in d['runs']:line('DISPATCH',[run['from'],run['to']],yellow,3)
for i in [4,5,6]:
 point=read('dock-survey')['ports'][f'Input{i}']
 a,b,c=[point[k]/100 for k in 'xyz']
 color=yellow if i==5 else grey
 axs[0].scatter(a,b,color=color,s=50)
 axs[0].text(a,b+.9,str(i),ha='center',color=color)
 m.add_text(f'INPUT {i}',height=.32,dxfattribs={'layer':'DISPATCH' if i==5 else 'EXISTING'}).set_placement((a-.8,-b-.5,c))
axs[0].text(x,y,'E1 NORTH',color=ink,ha='center')
axs[0].text(x+1,-926.5,'Mk.1 lift',color=yellow)
axs[1].text(-934,106.3,'Buffer',color=ink,ha='center')
axs[1].text(-935,100,'Mast',color=grey,ha='right')
axs[1].text(-925.4,99,'9.22 m drop',color=yellow,ha='right')
axs[1].text(-922.5,94.7,'Input 5',color=yellow,ha='center')
fig.text(.066,.92,'E1    /    NORTH RECEIVER',fontsize=23,color=ink)
fig.text(.615,.927,'PHASE 4     •     SHARED ADS AND MFG FREIGHT',color=yellow)
fig.text(.068,.101,'ST-106 / ST-107   →   Foreman, one product at a time   →   North buffer +104 m   →   16.70 m conveyor and lift   →   Elevator',color=ink,fontsize=13)
fig.text(.068,.052,'All dimensions in metres. Input 4 and 6 connections retained. DXF uses north-positive Y. The next load waits for elevator acceptance.',color=grey)
fig.savefig(out/'E1-north.png',dpi=140)
cad.saveas(out/'E1-north.dxf')
assert not ezdxf.readfile(out/'E1-north.dxf').audit().has_errors
