"""Record a read-only O2 duty test. Never close a job from a single rate reading."""
import argparse
import json
import time
from pathlib import Path
import actions
import foreman as f

ROOT = Path(__file__).resolve().parents[1] / 'planner/runs/o2/commission/design'


def snapshot():
    api = f.api_cache()
    with actions.bridge() as client:
        token = actions.client_scope.set(client)
        try:
            st = actions.status()
            f.need(st['session']=='test' and not st['paused'], 'Load the test world')
            worker = actions.call('warehouse', op='electronics', command='status',
                                  session='test', expected_epoch=st['epoch'])
        finally:
            actions.client_scope.reset(token)
    f.need(worker['version'] >= 6 and not worker.get('fault'), 'Check R2')
    totals = worker['totals']
    machines = {v['ID']:v for v in api('getFactory')}
    grid, = [v for v in api('getPower') if v['AssociatedCircuits']==[12]]
    f.need(not grid['FuseTriggered'] and grid['BatteryCapacity']==100, 'Check circuit 12')
    gen, = [v for v in api('getGenerators') if v['ID']=='Build_GeneratorFuel_C_2146591345']
    f.need(gen['PowerInfo']['CircuitID']==12, 'Check generator connection')
    rates = {}
    for key in [1968,1967,1943,1942,1941]:
        m = machines[f'Build_OilRefinery_C_214719{key}']
        f.need(m['PowerInfo']['CircuitID']==12, 'Refinery circuit changed')
        item = 'Fuel' if key==1941 else 'Plastic'
        product, = [p for p in m['production'] if p['Name']==item]
        rates[item] = rates.get(item,0) + product['CurrentProd']
    return dict(at=time.time(),epoch=st['epoch'],full=gen['PowerShards']>=1,mw=grid['PowerProduction'],
                demand=grid['PowerConsumed'],energy=grid['BatteryPercent'],
                fuelInlet=sum(v['Amount'] for v in gen['FuelInventory'] if v['Name']=='Fuel'),
                shipped=totals.get('Desc_Plastic_C',0),computers=totals.get('Desc_Computer_C',0),
                plastic=rates['Plastic'],fuel=rates['Fuel'])


def assess(rows):
    last = rows[-1]
    full=last.get("full",False)
    mw,plastic,fuel=(333,79.9,26.60) if full else (249,59.9,19.95)
    good = []
    for r in reversed(rows):
        if (r['epoch']!=last['epoch'] or r.get('full',False)!=full or r['mw']<mw or r['plastic']<plastic
                or r['fuel']<fuel or r['demand']>200 or r['fuelInlet']<1
                or (good and not 0 < good[-1]['at']-r['at'] <= 25)):
            break
        good.append(r)
    duration = last['at']-good[-1]['at'] if good else 0
    return dict(secondsAtTarget=int(duration),
                batteryGain=round(last['energy']-rows[0]['energy'],2),
                plasticSent=last['shipped']-rows[0]['shipped'],
                computersDispatched=last['computers']-rows[0]['computers'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--samples',type=int,default=1)
    args = parser.parse_args()
    f.need(1<=args.samples<=360,'Use 1 to 360 samples')
    rows = []
    dest = ROOT / time.strftime('duty-%Y%m%d-%H%M%S.json')
    for i in range(args.samples):
        try:
            r = snapshot()
        except FileExistsError:
            time.sleep(2)
            r = snapshot()
        if rows:
            f.need(r['epoch']==rows[0]['epoch'] and r['shipped']>=rows[-1]['shipped']
                   and r['computers']>=rows[-1]['computers'],'Session or receipt counter changed')
        rows.append(r)
        print(time.strftime('%H:%M:%S'),round(r['plastic'],2),round(r['fuel'],2),
              r['mw'],round(r['energy'],2),assess(rows),flush=True)
        if args.samples > 1:
            tmp = dest.with_suffix('.tmp')
            tmp.write_text(json.dumps(dict(samples=rows,results=assess(rows)),indent=2)+'\n')
            tmp.replace(dest)
        if i+1 < args.samples:
            time.sleep(10)
