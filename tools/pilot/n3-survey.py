"""Show the verified N3 frame and verified utility connections in world metres."""
from pathlib import Path
import json, math
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import ezdxf
from matplotlib.patches import Rectangle
runs=Path(__file__).resolve().parents[1]/'planner/runs'
root=runs/'n3'
cad=root/'site-cad'
read=lambda k:json.loads((root/'commission'/(k+'.json')).read_text())
points=read('profile-3')
assert len(points)==96
good=[z for x,y,z,k,ok in points if ok and k=='LandscapeStreamingProxy']
assert len(good)==93
obstacles=read('N3-capsules')['probes']
clear=read('N3-capsules-136')['probes']
assert len(clear)==len(obstacles)==300 and all(not o['hit'] for o in clear)
assert sum(o['hit'] for o in obstacles)==23
assert not any(820<=o['x']<=956 and 856<=o['y']<=912 for o in read('actors'))
well=read('water-asbuilt')
f, = [q for q in json.loads((root/'project.json').read_text())['packages'] if q['id']=='F-N3']
assert f['footprint']==dict(x0=828,x1=948,y0=864,y1=904,z=136)
trunk=json.loads((runs/'n1/commission/as-built.json').read_text())['wires'][4]['xyz']
doc=ezdxf.new('R2010',setup=True)
doc.units=6
m=doc.modelspace()
ink,teal,amber,bg,muted,blue='#f4f7fb','#47e2c0','#ffbc59','#0b1926','#bed3e3','#6ccfff'
fig=plt.figure(figsize=(15,9),facecolor=bg)
ax=fig.add_axes([.055,.112,.55,.70],facecolor='#12293b',xlim=(807,1020),ylim=(1012,810),aspect='equal')
ax.tick_params(colors=muted)
ax.grid(color='#416073',alpha=.48)
for layer,c in [('INSTALLED',7),('N3',3),('WATER',4),('CHECK',30),('GROUND',8)]:doc.layers.add(layer,color=c)
def line(pts,layer,c,style='-'):
    ax.plot(*list(zip(*pts))[:2],ls=style,color=c,lw=1.8)
    m.add_polyline3d([(x,-y,z)for x,y,z in pts],dxfattribs={'layer':layer})
def tag(x,y,s,c=ink,layer='INSTALLED'):
    ax.text(x,y,s,color=c,weight='bold',size=10)
    m.add_text(s,height=2.5,dxfattribs={'layer':layer}).set_placement((x,-y,0))
for x,y,size,z,layer,c in [(828,864,120,136,'N3',teal),(860,944,72,120,'INSTALLED',ink)]:
    line([(x+dx,y+dy,z)for dx,dy in [(0,0),(size,0),(size,40),(0,40),(0,0)]],layer,c)
for x,y,z,kind,ok in points:
    ax.scatter(x,y,color=teal if ok else amber,s=14 if ok else 70,marker='o' if ok else 'x')
    if ok:m.add_point((x,-y,z),dxfattribs={'layer':'GROUND'})
    else:m.add_circle((x,-y,0),2,dxfattribs={'layer':'CHECK'})
for o in read('actors'):
    ax.scatter(o['x'],o['y'],s=6,c=muted,alpha=.5)
line(well["wire"]["pair"],"INSTALLED",amber)
line(trunk,'INSTALLED',amber)
issued=read('works')
built=read('n3-asbuilt')
assert built['stamps'][0]['objects']==issued['entities']==577 and built['grid']
feed=read('hall-feeder')
line([tuple(p[k]/100 for k in 'xyz') for p in feed['sockets']],'INSTALLED',amber)
for pad in issued['pads']:
    x,y,z=pad['center']
    ax.scatter(x,y,marker='s',s=23,color=ink)
    m.add_point((x,-y,z),dxfattribs={'layer':'INSTALLED'})
for member in issued['members']:
    a,b=member['p'],member['q']
    m.add_line((a[0],-a[1],a[2]),(b[0],-b[1],b[2]),dxfattribs={'layer':'INSTALLED'})
gas,water=issued['risers']
for pipe,color in [(gas,teal),(water,blue)]:
    line(pipe['line'],'INSTALLED',color)
verified=read("utilities-verified")
assert len(verified["water"]["joints"])==16 and len(verified["gas"]["joints"])==18
assert len(verified["wires"])==3 and verified["checks"][0]["count"]==50
def metres(q):return tuple(q[k]/100 for k in "xyz")
for key,layer,color in [("gas-outlet","N3",teal),("gas-intake","N3",teal),("water-link","WATER",blue)]:
    link=read("n3-"+key)
    assert link["line"]["name"] in verified["water" if layer=="WATER" else "gas"]["path"]
    line([metres(q)for q in link['preview']['trace']],layer,color)
for key in ['lo-feed','hi-feed','post-feed']:
    line([metres(q)for q in read('n3-'+key)['sockets']],"INSTALLED",amber)
profile=read("gas-profile")
for run in profile["runs"]:
    line([q["p"] for q in run["probes"]],"N3",teal)
for x,y,z in profile["centers"]:
    line([(x+a,y+b,z)for a,b in [(-4,-4),(4,-4),(4,4),(-4,4),(-4,-4)]],"N3",teal)
    ax.scatter(x,y,s=65,marker='o',color=teal)
    m.add_circle((x,-y,z),3,dxfattribs={'layer':'N3'})
for key in ["lower","upper"]:
    x,y,z=metres(read("n3-"+key+"-lift")["result"]["position_cm"])
    m.add_circle((x,-y,z),1.5,dxfattribs={'layer':'WATER'})
    ax.scatter(x,y,s=45,marker="s",color=blue)
for asset in well['placements']:
    x,y,z=asset['at']
    ax.scatter(x,y,c=blue,s=70,marker='D')
    m.add_circle((x,-y,z),3,dxfattribs={'layer':'WATER'})
tag(830,858,'N3   /   Installed',teal,'N3')
tag(887,975,'N2   /   Fusion')
tag(819,1004,'N1   /   42      40')
tag(953,830,'Water core 13',blue,'WATER')
tag(897,846,'Water 81',blue,'WATER')
tag(948,925,'Power',amber)
def note(x,y,s,n=13,c=muted):fig.text(x,y,s,color=c,fontsize=n,weight='bold')
note(.066,.91,'N3   /   North cooling hall',26,ink)
note(.066,.854,'As built    •    Plan view in world metres    •    North up    •    Teal nitrogen   /   Blue water   /   Gold power',15)
for y,title,a,b,c in [
 (.76,'01   /   120 × 40 m hall','Floor +136 m above 23 foliage hits at +120.',f'93 ground hits from +{min(good):.1f} to +{max(good):.1f} m.',teal),
 (.59,'02   /   16 footings verified','300 clear samples at the higher level.','577 parts and the 64 m feeder verified.',amber),
 (.42,'03   /   Separate nitrogen supply','Outlet 42 feeds three 400 m³ buffers.','18 joints to N3. Outlet 40 stays on N2.',teal),
 (.25,'04   /   Water lift installed','Outlet 81 via two 4 MW pumps.','16 joints to N3. Pump centres +112.5 / +128.5 m.',blue)]:
    note(.58,y,title,16,c)
    note(.58,y-.048,a)
    note(.58,y-.084,b)
note(.58,.085,'Verified in save   /   Access stairs still pending',13,amber)
fig.savefig(cad/'N3-survey.png',dpi=125)
doc.saveas(cad/'N3-survey.dxf')
assert not ezdxf.readfile(cad/'N3-survey.dxf').audit().errors
