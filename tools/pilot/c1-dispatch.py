"""Bounded FRM observation of C1, HM-1 and G3. Factory rates use game seconds."""
import json,time,sys
from freight import fetch,ROOT
path=ROOT.parent/'c1/commission/dispatch.jsonl'
def sample():
    s=fetch('SessionInfo')
    assert s['SessionName']=='test' and not s['IsPaused']
    plants=fetch('Factory')
    def amount(a,key):
        return sum(v['Amount'] for v in a if v['Name']==key)
    supply={m['ID'][-10:]:m for m in fetch("Extractor")}
    tanks={m["ID"][-10:]:m for m in fetch("StorageInv")}
    power=next(g for g in fetch('Power') if 3 in g['AssociatedCircuits'])
    coal=[m for m in fetch('Generators') if m['PowerInfo']['CircuitID']==3 and 'Coal' in m['ID']]
    def stock(k,name):return amount(tanks[str(k)]['Inventory'],name)
    row=dict(at=time.time(),play=s['TotalPlayDuration'],
        spare=round(power['PowerCapacity']-power['PowerConsumed'],2),battery=round(power['BatteryPercent'],1),trip=power['FuseTriggered'],
        idle={m['ID'][-10:]:{i['Name']:round(i['Amount'],2) for i in m['FuelInventory']} for m in coal if m['DynamicProdCapacity']==0},
        water=[round(supply[k]['production'][0]['CurrentProd'],2) for k in '2147051183 2146743816 2146939710 2147398411 2145227088'.split()],
        resin=next(p['CurrentProd'] for m in plants if m['ID'].endswith('2147149150') for p in m['production'] if p['Name']=='Polymer Resin'),
        plastic=sum(i['CurrentProd'] for m in plants for i in m['production'] if i['Name']=='Plastic'),
        plasticDemand=sum(i['MaxConsumed'] for m in plants for i in m['ingredients'] if i['Name']=='Plastic'),
        concrete=stock(2146501830,'Concrete'),plates=stock(2146501829,'Reinforced Iron Plate'),
        hubConcrete=stock(2147267621,'Concrete'),hubPlates=stock(2147267460,'Reinforced Iron Plate'),
        rcu=stock(2146645565,'Radio Control Unit'),
        c1=[round(m['production'][0]['CurrentProd'],2) for m in sorted(plants,key=lambda t:t['ID'],reverse=True)
            if m['ID'][-10:] in ('2146501934','2146501933','2146501932','2146501867')])
    assert len(row['c1'])==4
    return row
if __name__=='__main__':
    for i in range(int(sys.argv[1]) if len(sys.argv)>1 else 1):
        if i:time.sleep(14)
        row=sample()
        if not i:print(row,flush=True)
        with path.open('a')as f:print(json.dumps(row),file=f)
