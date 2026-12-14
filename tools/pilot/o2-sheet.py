"""Field issue O2-01. DXF in metres, north up, elevations per pipe centre."""
from pathlib import Path
import json
import math
import ezdxf
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt

base = Path(__file__).resolve().parents[1] / 'planner/runs/o2'
cad = base/'site-cad'

def read(key):
    return json.loads((base/'commission'/f'{key}.json').read_text())

verify = read('verified-extractor')
assert verify['phase'] == 'extractor'
pump = read('extractor')['result']
xyz = [pump['position_cm'][k]/100 for k in 'xyz']
power = [(477.176,-18.810,138.771),(477,-67.004,138.800),(508.597,-58.204,140.778)]
main = read('main')
pipe = [main['start'], *read('main-trace'), main['end']]
port = read('oil-ports')['pipes']['rows'][0]['ports']['FGPipeConnectionFactory']
assert math.dist(pipe[0], [port[k]/100 for k in 'xyz']) < .015
plant = [(504,-296,136),(544,-296,136),(544,-160,136),(504,-160,136),(504,-296,136)]
doc = ezdxf.new('R2010',setup=True)
doc.units = 6
m = doc.modelspace()
for k,pts,color in [('POWER_INSTALLED',power,3),('PIPE_INSTALLED',pipe,30),('SLAB_INSTALLED',plant,5)]:
    doc.layers.add(k,color=color)
    m.add_polyline3d([(x,-y,z) for x,y,z in pts],dxfattribs={'layer':k})
m.add_circle((xyz[0],-xyz[1],xyz[2]),1)
m.add_text('458 - PUMP / 120 m3/min',height=2).set_placement((500,46))
m.add_text('O2-01 | ENU m | Y=-game Y | O2-A installed | G4 circuit 12',height=3).set_placement((470,307))
doc.set_modelspace_vport(height=340,center=(514,160))
doc.saveas(cad/'O2.dxf')
bg='#091622'; ink='#f2f5f8'; teal='#40d9b4'; orange='#ffb551'
fig=plt.figure(figsize=(14,8),facecolor=bg)
ax=fig.add_axes([.05,.13,.44,.70],facecolor='#0e2333')
ax.set_xlim(464,520);ax.set_ylim(-12,-74);ax.set_aspect('equal')
ax.grid(alpha=.15);ax.tick_params(colors='#9db4c4',labelsize=12)
for spine in ax.spines.values():spine.set_visible(False)
for pts,color,style in [(pipe,orange,'-'),(power,teal,'-')]:
    ax.plot(*list(zip(*pts))[:2],style,lw=3.2,color=color,marker='o',ms=2)
ax.scatter(*xyz[:2],s=330,color=ink,marker='s')
ax.text(494,-51,'458',ha='center',color=ink,size=16,weight='bold')
ax.text(493,-28,'Outlet',color=orange,size=13,ha='center')
def note(x,y,s,size,color=ink,weight='normal'):
    fig.text(x,y,s,size=size,color=color,weight=weight)
note(.055,.92,'O2   /   NORTH OIL FIELD',26,ink,'bold')
note(.055,.865,'01    /    Power diversion and crude intake',17)
note(.055,.046,'North up     /     Game metres     /     '+read('design/as-built')['save'],13)
note(.52,.775,'INSTALLED',16,teal,'bold')
note(.52,.70,'2 spans on the west bypass',22,ink,'bold')
note(.52,.633,'Old crossing removed    /    2 cable recovered',15)
note(.52,.575,'Extractor at 494.04, −47.44, Z 131.92',15)
note(.52,.513,'Powered    /    120 m³/min at 100%',15)
note(.52,.395,'INSTALLED MAIN',16,orange,'bold')
note(.52,.32,f'{sum(map(math.dist,pipe,pipe[1:])):.0f} m crude route',22,ink,'bold')
note(.52,.254,'Design flow    /    120 m³ per minute',15)
note(.52,.196,'Rise to high point    /    6.08 m',15)
note(.52,.137,'Keep all nine working joints in place.',15)
fig.savefig(cad/'O2.png',dpi=120)
