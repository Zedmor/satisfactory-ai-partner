"""Read-only South commissioning trend. Supply and reserve are checked separately."""
import argparse
import json
import time
from freight import fetch, ROOT

OUT = ROOT.parent / 'r1'
UNITS = ['2147149146','2147149145','2146747139']


def observe():
    session = fetch('SessionInfo')
    assert session['SessionName']=='test' and not session['IsPaused']
    grids = fetch('Power')
    main, = [p for p in grids if 3 in p['AssociatedCircuits']]
    aux, = [p for p in grids if 1 in p['AssociatedCircuits']]
    units = {m['ID'].split('_')[-1]:m for m in fetch('Generators')}
    row = [units[k] for k in UNITS]
    assert all(g['PowerInfo']['CircuitID']==3 for g in row)
    pump, = [m for m in fetch('Extractor') if m['ID'].endswith('_2147361227')]
    factory = fetch('Factory')
    refinery, = [m for m in factory if m['ID'].endswith('_2147149150')]
    downstream = [m for m in factory if m['Recipe'] in ('Plastic','Rubber')]
    assert len(downstream)==6
    products = {v['Name']:v['CurrentProd'] for v in refinery['production']}
    oil = pump['production'][0]
    return dict(at=time.time(),clock=session['TotalPlayDuration'],
                mw=[g['DynamicProdCapacity'] for g in row],
                stock=[sum(i['Amount'] for i in g['FuelInventory'] if i['Name']=='Fuel') for g in row],
                fuel=products['Fuel'],resin=products['Polymer Resin'],
                crudeCapacity=oil['MaxProd'],crudeReported=oil['CurrentProd'],
                demand=sum(m['ingredients'][0]['CurrentConsumed'] for m in downstream+[refinery]),
                crudeMin=min(sum(i['Amount'] for i in m['InputInventory'] if i['Name']=='Crude Oil')
                             for m in downstream+[refinery]),
                spare=main['PowerCapacity']-main['PowerConsumed'],battery=main['BatteryPercent'],
                auxMargin=aux['PowerCapacity']-aux['PowerMaxConsumed'],
                trip=any(p['FuseTriggered'] for p in grids))


def verify(rows):
    assert len(rows)>=20 and rows[-1]['at']-rows[0]['at']>=100
    assert all(0<b['at']-a['at']<12 for a,b in zip(rows,rows[1:]))
    assert rows[-1]['clock']>rows[0]['clock']
    for r in rows:
        assert r['mw']==[250,250,250] and min(r['stock'])>0, r
        assert r['fuel']>=59.9 and r['resin']>=44.9 and r['demand']>=269.9, r
        assert r['crudeCapacity']>=275.9 and r['crudeMin']>0, r
        assert r['spare']>=114 and r['auxMargin']>0 and not r['trip'], r
    print(len(rows), 'samples, seconds', round(rows[-1]['at']-rows[0]['at']),
          'minima', {k:round(min(r[k] for r in rows),2) for k in
          ('spare','battery','auxMargin','crudeMin','crudeReported','demand','fuel','resin')},
          'minimum fuel per generator', [round(min(r['stock'][j] for r in rows),2) for j in range(3)])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--test', action='store_true')
    args=parser.parse_args()
    if not args.test:
        print(observe())
    else:
        samples=[]
        with (OUT / time.strftime('south-%Y%m%d-%H%M%S.jsonl')).open('x') as f:
            print(f.name,flush=True)
            for i in range(31):
                if i:
                    time.sleep(5)
                samples.append(observe())
                print(json.dumps(samples[-1]),file=f,flush=True)
        verify(samples)
