"""N3 installed process flow and nominal rates."""
import argparse
import json
import runpy
from pathlib import Path
import ezdxf
import matplotlib
matplotlib.use('Agg')
from matplotlib import pyplot as plt
from matplotlib.patches import Rectangle
runs = Path(__file__).resolve().parents[1]/"planner/runs"
d = json.loads((runs/"r1/demand.json").read_text())
port, = [p for p in d["ports"] if p["id"]=="BP_FrackingSatellite42"]
assert not port["available"] and port["purity"]=="pure"
a = {(r["item"],r["source"]):r["count"] for r in d["allocations"]}
direct = a["Cooling System","Particle Accelerator"]
indirect = a["Turbo Motor","Particle Accelerator"]*4
assert (direct,indirect)==(50,40)
assert [d["totals"][k] for k in ("Cooling System","Heat Sink","Thermal Propulsion Rocket","Nuclear Pasta")]==[2240,4480,250,100]
assert a["Cooling System","Thermal Propulsion Rocket"]==750
assert a["Cooling System","Particle Enrichment"]==200
assert a["Cooling System","Turbo Motor"]==1240
for item,source,qty in [('Water','Cooling System',11200),('Nitrogen Gas','Cooling System',56000),
                        ('Rubber','Cooling System',4480),('Alclad Aluminum Sheet','Heat Sink',22400),
                        ('Copper Sheet','Heat Sink',13440)]:
    assert a[item,source]==qty
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--operating',action='store_true',help='Issue the operating revision from a tested three-unit line')
operating=parser.parse_args().operating
commission=runs/'n3/commission'
if operating:
    samples=[json.loads(line) for line in (commission/'balance.jsonl').read_text().splitlines()]
    summary=runpy.run_path(str(Path(__file__).with_name("n3-duty.py")))["stats"](samples)
    assert summary['seconds']>=300 and summary['maxGap']<=25
    assert summary['gasMin']>=25 and summary['spare']>=150 and not summary['trip'] and not summary['discharge']
    assert abs(summary['received']-summary['seconds']/20)<=1
    for row in samples:
        assert row["cooling"]["speed"]==50 and row["sinks"]["speed"]==80
        assert row["cooling"]["running"] and row["sinks"]["running"]
        assert abs(row['supply']-75)<.01
    power=round(max(r['sinks']['mw']+r['cooling']['mw'] for r in samples),1)
cad=runs/'n3/site-cad'
cad.mkdir(exist_ok=True,parents=True)
doc=ezdxf.new('R2010',setup=True)
doc.units=0
m=doc.modelspace()
pal={'NOTE':('#bfd2e4',7),'FLOW':('#54e3c2',3),'HOLD':('#ffc670',30),'FLUID':('#65caff',4)}
for k,(_,c) in pal.items():doc.layers.add(k,color=c)
fig=plt.figure(figsize=(16,9),facecolor='#0b1926')
ax=fig.add_axes([0,0,1,1],xlim=(0,160),ylim=(0,90))
ax.axis('off')
def label(x,y,s,h=1.55,k='NOTE'):
    ax.text(x,y,s,fontsize=h*8,color=pal[k][0],weight='bold',va='baseline')
    m.add_text(s,height=.78*h,dxfattribs={'layer':k}).set_placement((x,y))
def box(x,y,w,h,k):
    ax.add_patch(Rectangle((x,y),w,h,lw=1.4,fc='#142b41',ec=pal[k][0]))
    m.add_lwpolyline([(x,y),(x+w,y),(x+w,y+h),(x,y+h)],close=True,dxfattribs={'layer':k})
def flow(pts,k='FLOW'):
    x,y=pts[-1]
    for path in [pts,[(x-1,y+.6),(x,y),(x-1,y-.6)]]:
        ax.plot(*zip(*path),c=pal[k][0],lw=1.7)
        m.add_lwpolyline(path,dxfattribs={'layer':k})
label(5,82,'N3    /    Cooling systems',3.15,'FLOW')
label(108,83,'PFD   02     /     OPERATING' if operating else 'PFD   01     /     DESIGN RATES',1.8,'HOLD')
label(5,76,'Phase 4     •     3 systems/min     •     Hourly requirements at rated output     •     Circuit 3     •     Rates per minute' if operating else 'Phase 4     •     One line at 2.4 systems/min     •     Solids target 60 min    •    Gas capacity 60 min     •     Flows per minute',1.75)
for x,y,w,h,k,rows in [
 (5,49,34,20,'NOTE',['01   Material docks','Alclad sheets   24','Copper sheets   14.4','Stock   1,440  /  864']),
 (46,49,30,20,'FLOW',['02   Heat sinks','Assembler   64%','Output   4.8','Direct belt']),
 (5,23,34,20,'FLUID',['03   Utilities','N1 Gas   60 m³','Water   12 m³','Source tested at 30']),
 (46,23,30,20,'NOTE',['04   Rubber dock','Rubber   4.8','Stock   288','Verify surplus']),
 (91,42,29,24,'FLOW',['05   Cooling','Blender   40%','Output   2.4','Single line']),
 (127,42,28,24,'FLOW',['06   Dispatch','Buffer   144','First lot   400','Research first'])]:
    if operating:
        rows= [rows[0]]+{
            '01':['Alclad sheets   30','Copper sheets   18','Hourly   1,800 / 1,080'],
            '02':['Assembler   80%','Output   6','Direct belt'],
            '03':['N1 gas   75 m³','Water   15 m³','Outlet 42 at limit'],
            '04':['Rubber   6','Hourly   360','Protect T1 stock'],
            '05':['Blender   50%','Output   3','Single line'],
            '06':['ST-106','T1 motors','T2 rockets']
        }[rows[0][:2]]
    box(x,y,w,h,k)
    for j,t in enumerate(rows):label(x+1.7,y+h-4.2-j*(h-6)/3,t,1.55,k if j==0 else 'NOTE')
flow([(39,59),(46,59)])
flow([(76,59),(91,59)])
flow([(76,34),(82,34),(82,52),(91,52)])
flow([(39,31),(42,31),(42,20),(87,20),(87,46),(91,46)],'FLUID')
flow([(120,54),(127,54)])
label(92,35,'2,240 total   /   12 h 27 min at 3/min' if operating else '2,240 total   /   15 h 33 min at design rate',1.7,'FLOW')
label(92,30,'400   Particle Enrichment and 50 Turbo Motors')
label(92,26,'  90   Accelerator and 10 Turbo Motors')
label(92,22,'1,750   Rocket batches and 250 Turbo Motors')
label(5,13,'DUTY TEST' if operating else 'STARTUP',1.6,'HOLD')
label(26,13,f"{summary['received']} arrivals in {summary['seconds']} s    /    Process equipment {power} MW    /    Keep N2 on outlet 40." if operating else 'Keep outlet 40 on N2. Both utilities connected. Verify sustained receipts and protect the copper reserve.',1.5)
label(5,6,'N1     /     Outlet 42 at (846.61, 992.03, 100.50) m     •     Process diagram only     •     No pipe route or site clearance implied',1.46)
stem="N3-operating" if operating else "N3-flow"
fig.savefig(cad/(stem+'.png'),dpi=130)
doc.saveas(cad/(stem+'.dxf'))
assert not ezdxf.readfile(cad/(stem+'.dxf')).audit().errors
if operating:
    event={"rate":3,"power":power,"seconds":summary["seconds"],"arrivals":summary["received"],
           "inputs":{"Alclad Aluminum Sheet":30,"Copper Sheet":18,"Nitrogen Gas":75,"Rubber":6,"Water":15}}
    (commission/'n3-operating.json').write_text(json.dumps(event,indent=2)+"\n")
